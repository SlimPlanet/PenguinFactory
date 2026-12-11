import ast
import asyncio
import json
import logging
import os
import re
import signal
import sys
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Protocol

import httpx
from psycopg.types.json import Jsonb
from pydantic import BaseModel, TypeAdapter

from ..settings import AppSettings, DeliverySettings, GitHubSettings
from .domain import CalculatorExample, State
from .github import GitHub, ProjectCard, Pull
from .storage import Card, Ledger

logger = logging.getLogger(__name__)


class UncertainPublication(RuntimeError):
    pass


class DevelopmentBusy(RuntimeError):
    pass


class NoSourceChange(ValueError):
    pass


class CodeGenerationError(RuntimeError):
    pass


@dataclass(frozen=True)
class Result:
    status: int
    output: str


async def run(
    *command: str, directory: Path, timeout: int, env: dict[str, str], stdin: bytes | None = None,
) -> Result:
    process = await asyncio.create_subprocess_exec(
        *command,
        cwd=directory,
        env=env,
        start_new_session=True,
        stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    try:
        output, _ = await asyncio.wait_for(process.communicate(stdin), timeout)
    except (TimeoutError, asyncio.CancelledError):
        if process.returncode is None:
            os.killpg(process.pid, signal.SIGKILL)
        await process.wait()
        raise
    return Result(process.returncode or 0, output.decode(errors="replace").strip())


class CodeAgent(Protocol):
    async def implement(
        self, checkout: Path, prompt: str, *, target_module: str | None = None, scaffold_route: bool = False,
    ) -> None: ...


class CopilotSDK:
    def __init__(self, settings: AppSettings, path: str):
        self.settings = settings
        self.path = path

    async def implement(
        self, checkout: Path, prompt: str, *, target_module: str | None = None, scaffold_route: bool = False,
    ) -> None:
        source_root = Path(__file__).resolve().parents[2]
        model = self.settings.models
        with TemporaryDirectory(prefix="penguin-copilot-home-") as home:
            environment = {
                "PATH": self.path,
                "HOME": home,
                "PYTHONPATH": str(source_root),
                "PENGUIN__MODELS__LLM_URL": model.code_llm_url or model.llm_url,
                "PENGUIN__MODELS__LLM_NAME": model.code_llm_name or model.llm_name,
                "PENGUIN__MODELS__LLM_KEY": model.llm_key.get_secret_value(),
                "PENGUIN__DELIVERY__CODE_TOOL_BUDGET": str(self.settings.delivery.code_tool_budget),
                "PENGUIN__DELIVERY__COPILOT_TIMEOUT": str(self.settings.delivery.copilot_timeout),
                "COPILOT_CLI_PATH": str(
                    self.settings.delivery.copilot_runtime.expanduser().resolve(strict=True)
                ),
            }
            result = await run(
                sys.executable, "-m", "penguin_factory.agents.copilot_worker",
                directory=checkout, timeout=self.settings.delivery.copilot_timeout + 5, env=environment,
                stdin=json.dumps({"workspace": str(checkout), "prompt": prompt,
                                  "target_module": target_module, "scaffold_route": scaffold_route}).encode(),
            )
        if result.status:
            raise CodeGenerationError(f"Le SDK n’a pas produit de module (code {result.status}).")


@dataclass(frozen=True)
class Verification:
    passed: bool
    summary: str
    diagnostic: str = ""


class VerifiedSources(BaseModel):
    base: str
    files: dict[str, str]


class Verifier(Protocol):
    async def inspect(self, checkout: Path, examples: list[CalculatorExample]) -> Verification: ...


class ContainerVerifier:
    def __init__(self, settings: DeliverySettings, env: dict[str, str]):
        self.settings = settings
        self.env = env

    async def verify(self, checkout: Path, examples: list[CalculatorExample]) -> bool:
        return (await self.inspect(checkout, examples)).passed

    async def inspect(self, checkout: Path, examples: list[CalculatorExample]) -> Verification:
        if not examples:
            return Verification(False, "Aucun cas d’acceptation approuvé.")
        name = f"penguin-verify-{checkout.parent.name}"
        command = self.settings.container_command
        contract = TypeAdapter(list[CalculatorExample]).dump_json(examples)
        try:
            created = await run(
                command, "create", "--name", name, "--pull", "never",
                "--network", "none", "--memory", "2g", "--cpus", "2", "--pids-limit", "128",
                "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                "--read-only", "--tmpfs", "/tmp:rw,noexec,size=128m",
                "-i", "-v", "/candidate", self.settings.verifier_image,
                directory=checkout, timeout=self.settings.code_timeout, env=self.env,
            )
            if created.status:
                raise RuntimeError("The isolated verifier image could not start")
            copied = await run(
                command, "cp", f"{checkout}/.", f"{name}:/candidate",
                directory=checkout, timeout=self.settings.code_timeout, env=self.env,
            )
            if copied.status:
                raise RuntimeError("The verified checkout could not be staged")
            result = await run(
                command, "start", "-a", "-i", name,
                directory=checkout, timeout=self.settings.code_timeout, env=self.env, stdin=contract,
            )
        finally:
            await run(command, "rm", "-f", "-v", name, directory=checkout, timeout=15, env=self.env)
        if result.status == 0:
            return Verification(True, f"Ruff et les {len(examples)} cas HTTP passent en isolation.")
        diagnostic = result.output[-4000:]
        if "VERIFIER_LINT" in diagnostic:
            codes = sorted(set(re.findall(r":\d+:\d+: ([A-Z]+\d+|invalid-syntax)\b", diagnostic)))
            suffix = f" ({', '.join(codes)})" if codes else ""
            return Verification(False, f"Ruff a rejeté le module produit{suffix}.", diagnostic)
        if case := re.search(r"VERIFIER_HTTP case (\d+)", diagnostic):
            return Verification(False, f"Le cas d’acceptation HTTP n°{case[1]} a échoué.", diagnostic)
        return Verification(False, "Le serveur candidat n’a pas passé la vérification isolée.", diagnostic)


class Developer:
    def __init__(
        self, github: GitHub, ledger: Ledger, agent: CodeAgent, verifier: Verifier,
        settings: DeliverySettings, git: GitHubSettings, path: str,
    ):
        self.github = github
        self.ledger = ledger
        self.agent = agent
        self.verifier = verifier
        self.settings = settings
        self.git = git
        self.path = path

    async def _git(self, directory: Path, *args: str, publish: bool = False) -> str:
        env = {
            "PATH": self.path, "HOME": str(directory.parent),
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0",
            "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.hooksPath", "GIT_CONFIG_VALUE_0": "/dev/null",
        }
        token = self.git.token
        if publish:
            if token is None:
                raise RuntimeError("Publication token is missing")
            import base64

            credential = base64.b64encode(f"x-access-token:{token.get_secret_value()}".encode()).decode()
            env.update({
                "GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_1": "http.https://github.com/.extraHeader",
                "GIT_CONFIG_VALUE_1": f"Authorization: Basic {credential}",
            })
        result = await run("git", *args, directory=directory, timeout=self.git.request_timeout, env=env)
        if result.status:
            raise RuntimeError(f"git {args[0]} exited with status {result.status}")
        return result.output

    async def work(self, item: str) -> None:
        async with self.ledger.lock(item) as locked:
            if not locked:
                raise DevelopmentBusy("This card is already being processed")
            card = await self.ledger.get(item)
            if card is None or card.state not in {State.QUEUED, State.CODING}:
                return
            field, board = await self.github.board()
            remote = next((entry for entry in board if entry.id == item), None)
            if remote is None:
                raise RuntimeError("Card is absent from the configured workshop board")
            if (card.spec is None or card.reviewed_hash != card.spec.fingerprint()
                    or not card.spec.calculator_examples):
                await self.ledger.transition(
                    card, State.BLOCKED, detail="Le développeur attend la spécification approuvée.",
                )
                await self.github.move(field, item, State.BLOCKED)
                return
            if card.state == State.QUEUED:
                card = await self.ledger.transition(card, State.CODING)
            await self.github.move(field, item, State.CODING)
            branch = self.github.feature_branch(card.issue_number)
            try:
                pull = await self.github.pull_for_branch(branch)
                if pull is None:
                    pull = await self._implement(card, remote, branch)
                elif not card.head_sha or pull.head["sha"] != card.head_sha:
                    raise UncertainPublication("La PR déjà ouverte ne correspond pas au commit vérifié.")
            except UncertainPublication:
                raise
            except (RuntimeError, ValueError, TimeoutError) as error:
                logger.warning("Development failed for issue %s: %s", card.issue_number, error)
                detail = str(error) if isinstance(error, CodeGenerationError) else "Publication arrêtée."
                await self.ledger.transition(card, State.FAILED, detail=detail)
                await self.github.move(field, item, State.FAILED)
                return
            head = str(pull.head["sha"])
            await self.ledger.transition(
                card, State.TESTING, pull=pull.number, head=head,
                detail=f"Le développeur a ouvert la PR #{pull.number} ({head[:8]}). Le QA attend la CI.",
            )
            await self.github.move(field, item, State.TESTING)

    async def _implement(self, card: Card, remote: ProjectCard, branch: str) -> Pull:
        assert card.spec is not None
        async with self.ledger.db.connection() as conn:
            row = await (await conn.execute(
                "SELECT publish_attempted, head_sha, verified_sources FROM cards WHERE item_id = %s",
                (card.item_id,),
            )).fetchone()
        assert row
        if self.github.mcp is not None and row["verified_sources"] is not None:
            sources = VerifiedSources.model_validate(row["verified_sources"])
            return await self._publish_verified_sources(card, remote, branch, sources)
        if row["publish_attempted"]:
            raise UncertainPublication("Reconcile the pull request before retrying publication")
        with TemporaryDirectory(prefix="penguin-code-") as temporary:
            checkout = Path(temporary).resolve() / "repo"
            await self._git(Path(temporary), "clone", "--no-tags", "--branch", self.git.default_branch,
                            f"https://github.com/{self.git.repository}.git", str(checkout))
            await self._git(checkout, "switch", "-c", branch)
            target = "src/penguin_calculator/operations.py"
            scaffold_route = self._has_empty_router(checkout / target)
            prompt = (
                "Implement the approved arithmetic operation. "
                "Return dict[str, str]. Follow the result strings and HTTP errors in the specification. "
                "Use Decimal with localcontext and enough precision for carry and fractional digits. "
                "For exact addition, preserve the maximum scale, using zero fractional digits for integers. "
                "Reject malformed operands with re.fullmatch before converting them to Decimal. "
                "Use no try/except for validated operands. "
                "If you raise inside an except block, use `raise ... from None`.\n\n"
                + card.spec.model_dump_json(include={
                    "functional_need", "architecture", "non_functional", "acceptance", "calculator_examples",
                })
            )
            if not scaffold_route:
                prompt = ('Return a complete module preserving the router and /api/calculate endpoint. '
                          "Keep the current operations. " + prompt)
            else:
                requirements = {"functional_need", "non_functional", "calculator_examples"}
                prompt = (
                    "Add only the approved behavior in calculate_value. Operands are finite Decimal values. "
                    "left_scale and right_scale already count the fractional digits of the input strings, "
                    "and a high-precision context is active. Return an exact fixed-point result string. "
                    "For addition, use the larger of the two supplied scales. "
                    + card.spec.model_dump_json(include=requirements)
                )
            attempts = self.settings.repairs + 1
            feedback = ""
            last_summary = "Aucun candidat vérifié."
            for attempt in range(1, attempts + 1):
                await self.ledger.report(card, f"Tentative {attempt}/{attempts}. Le SDK génère le module.")
                try:
                    await self.agent.implement(
                        checkout, prompt + feedback, target_module=target, scaffold_route=scaffold_route,
                    )
                    await self._format_module(checkout, target)
                    await self._stage_sources(checkout)
                except (CodeGenerationError, TimeoutError) as error:
                    result = Verification(False, str(error) or "Le délai du SDK est dépassé.")
                except NoSourceChange:
                    result = Verification(False, "Le module retourné ne modifie aucun fichier source.")
                else:
                    result = await self.verifier.inspect(checkout, card.spec.calculator_examples)
                    if result.passed:
                        result = await self._check_types(checkout, result)
                await self.ledger.report(card, f"Tentative {attempt}/{attempts}. {result.summary}")
                if result.passed:
                    break
                last_summary = result.summary
                if result.diagnostic:
                    feedback = f"\nPrevious verification failed: {result.summary}\n{result.diagnostic}"
                else:
                    feedback += f"\n{result.summary} Return a corrected complete module."
            else:
                raise CodeGenerationError(
                    f"La publication s’arrête après {attempts} tentatives. {last_summary}",
                )
            if self.github.mcp is not None:
                paths = await self._git(checkout, "diff", "--cached", "--name-only", "-z")
                files = {path: (checkout / path).read_text() for path in paths.rstrip("\0").split("\0")}
                base = await self._git(checkout, "rev-parse", "HEAD")
                sources = VerifiedSources(base=base, files=files)
                async with self.ledger.db.connection() as conn:
                    await conn.execute("UPDATE cards SET verified_sources = %s WHERE item_id = %s",
                                       (Jsonb(sources.model_dump()), card.item_id))
                await self.ledger.report(card, "Candidat vérifié conservé avant l’envoi par MCP.")
                return await self._publish_verified_sources(card, remote, branch, sources)
            await self._git(checkout, "-c", "user.name=Penguin Factory",
                            "-c", "user.email=penguin-factory@users.noreply.github.com",
                            "commit", "-m", f"Implement calculator issue #{card.issue_number}")
            head = await self._git(checkout, "rev-parse", "HEAD")
            await self._git(checkout, "push", "origin", f"HEAD:refs/heads/{branch}", publish=True)
            async with self.ledger.db.connection() as conn:
                await conn.execute(
                    "UPDATE cards SET head_sha = %s, publish_attempted = true WHERE item_id = %s",
                    (head, card.item_id),
                )
            try:
                return await self.github.open_pull(remote.content.title, branch, card.issue_number)
            except (httpx.HTTPError, RuntimeError) as error:
                raise UncertainPublication("Reconcile the pull request before retrying") from error

    async def _publish_verified_sources(
        self, card: Card, remote: ProjectCard, branch: str, sources: VerifiedSources,
    ) -> Pull:
        try:
            head = await self.github.publish_sources(
                branch, sources.base, sources.files, f"Implement calculator issue #{card.issue_number}",
            )
            async with self.ledger.db.connection() as conn:
                await conn.execute(
                    "UPDATE cards SET head_sha = %s, publish_attempted = true WHERE item_id = %s",
                    (head, card.item_id),
                )
            pull = await self.github.open_pull(remote.content.title, branch, card.issue_number)
            if pull.head["sha"] != head:
                raise RuntimeError("The pull request head differs from the verified commit")
            return pull
        except (httpx.HTTPError, RuntimeError, TimeoutError) as error:
            raise UncertainPublication(
                f"Publication MCP à reprendre pour l’issue #{card.issue_number}",
            ) from error

    async def _format_module(self, checkout: Path, target: str) -> None:
        module = checkout / target
        if not module.is_file() or module.is_symlink() or not module.resolve().is_relative_to(checkout):
            return
        ruff = str(Path(sys.executable).with_name("ruff"))
        environment = {"PATH": self.path}
        await run(ruff, "check", "--no-cache", "--fix-only", target,
                  directory=checkout, timeout=15, env=environment)
        await run(ruff, "format", "--no-cache", target, directory=checkout, timeout=15, env=environment)

    def _has_empty_router(self, module: Path) -> bool:
        if not module.is_file():
            return False
        try:
            tree = ast.parse(module.read_text())
        except SyntaxError:
            return False
        body = tree.body[1:] if ast.get_docstring(tree) is not None else tree.body
        starter = ["from fastapi import APIRouter", "router = APIRouter()"]
        return [ast.unparse(node) for node in body] == starter

    async def _check_types(self, checkout: Path, verified: Verification) -> Verification:
        pyright = str(Path(sys.executable).with_name("pyright"))
        result = await run(pyright, "--pythonpath", sys.executable, directory=checkout, timeout=45,
                           env={"PATH": self.path})
        if result.status:
            return Verification(False, "Pyright a détecté une erreur de typage.", result.output[-4000:])
        return Verification(True, f"{verified.summary} Pyright passe aussi.")

    async def _stage_sources(self, checkout: Path) -> None:
        paths = (await self._git(checkout, "ls-files", "-m", "-d", "-o", "--exclude-standard", "-z")) + (
            await self._git(checkout, "diff", "--cached", "--name-only", "-z")
        )
        if not paths:
            raise NoSourceChange("The code agent produced no source change")
        names = paths.removesuffix("\0").split("\0")
        for name in set(names):
            if not name.startswith(("src/", "frontend/src/")):
                raise ValueError(f"Unexpected path changed: {name}")
            file = checkout / name
            if file.is_symlink() or not file.resolve().is_relative_to(checkout):
                raise ValueError("Symlinks are outside the allowed change set")
        await self._git(checkout, "add", "--", "src", "frontend/src")
        staged = await self._git(checkout, "diff", "--cached", "--stat")
        if not staged:
            raise NoSourceChange("The code agent produced no source change")
