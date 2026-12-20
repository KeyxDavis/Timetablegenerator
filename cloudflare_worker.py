import os

os.environ["CLOUDFLARE_WORKERS"] = "1"

from workers import wsgi

from school_saas_backend import app

Default = wsgi.entrypoint(app)
