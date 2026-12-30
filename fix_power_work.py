#!/usr/bin/env python3
"""Fix crash in POST /api/v1/power/work for LAN clients without a bearer token.

Community Fork .14 reads the Authorization header with header(...).add(7) without
checking for NULL. LAN clients using automatic local access (for example Orbit
Zero before pairing) send no Authorization header, so the owner pointer becomes
0x7 and the service crashes on the first unauthenticated power/work request.
"""

import sys
from pathlib import Path

tree = Path(sys.argv[1])
routes = tree / "crates" / "orbit-archive" / "src" / "backend" / "http_routes.rs"

OLD = '                let owner = unsafe { response.header(c"Authorization").add(7) };\n'
NEW = (
    '                let header = response.header(c"Authorization");\n'
    '                let bearer = !header.is_null()\n'
    '                    && unsafe { CStr::from_ptr(header) }\n'
    '                        .to_bytes()\n'
    '                        .starts_with(b"Bearer ");\n'
    '                let owner = if bearer {\n'
    '                    unsafe { header.add(7) }\n'
    '                } else {\n'
    '                    c"lan-client".as_ptr()\n'
    '                };\n'
)

text = routes.read_text()
if text.count(OLD) != 1:
    raise SystemExit(f"expected one owner line in {routes}, found {text.count(OLD)}")
routes.write_text(text.replace(OLD, NEW))
print("power/work LAN fix applied to", routes)
