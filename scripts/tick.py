"""SlimFaaS job entry point. The deployment supplies the gateway and worker routes."""
import sys
from urllib.request import Request, urlopen

for route in sys.argv[2:]:
    request = Request(f"{sys.argv[1]}/function/{route}/tick", method="POST")
    with urlopen(request, timeout=240) as response:
        print(response.read().decode(), flush=True)
