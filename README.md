# flask-cloudflare-health
health app for android termux
GitHub + Flask + Cloudflare Tunnel + Android Termux
The simplest architecture is to keep all application logic and shell scripts in GitHub, while Termux acts as an independent runtime environment.

You will have:

One GitHub repository containing the Flask application and all scripts.

One independent project folder inside Termux.

Automatic clone on first execution.

Automatic git pull on subsequent executions.

Automatic Flask startup.

Automatic Cloudflare Quick Tunnel startup.

Only one Flask endpoint: /health.

No need to manually enter multiple commands every time.
