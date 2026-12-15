import {rename, writeFile} from "node:fs/promises";
await rename("dist-pages/pages.html", "dist-pages/index.html");
await writeFile("dist-pages/.nojekyll", "");
