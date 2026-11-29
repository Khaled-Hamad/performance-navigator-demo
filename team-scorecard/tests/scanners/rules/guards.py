import ssl
import subprocess

import httpx

# ruleid: rules-engine-no-orm
from django.db import transaction
from django.utils.safestring import mark_safe
from django.views.decorators.csrf import csrf_exempt


def scanner_negative_controls(text, cursor, client=httpx, atomic=transaction.atomic):
    # ruleid: no-dynamic-python-execution
    eval(text)
    # ruleid: no-disabled-tls-verification
    ssl._create_unverified_context()
    # ruleid: no-disabled-tls-verification
    httpx.get("https://example.com", verify=False)
    # ruleid: no-shell-subprocess
    subprocess.run(text, shell=True)
    # ruleid: no-interpolated-sql
    cursor.execute(f"SELECT * FROM example WHERE value = '{text}'")
    # ruleid: no-manual-html-trust
    mark_safe(text)
    # ok: no-interpolated-sql
    cursor.execute("SELECT * FROM example WHERE value = %s", [text])
    # ok: no-shell-subprocess
    subprocess.run(["python", "--version"], check=True)
    # ok: no-disabled-tls-verification
    httpx.get("https://example.com", verify=True)


# ruleid: no-csrf-exemption
@csrf_exempt
def unsafe_view(request):
    return request
