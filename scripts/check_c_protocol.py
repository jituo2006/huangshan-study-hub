"""Compile the actual board decoder natively and check representative wire cases.

Requires the same SDK cJSON source used by the board; does not claim hardware I/O.
"""
import ctypes
import json
import os
from pathlib import Path
import subprocess
import tempfile
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host/src"))
from studyhub.protocol import FrameDecoder, encode_frame


def main():
    sdk = (Path(sys.argv[1]) if len(sys.argv) > 1 else
           Path(os.environ.get("SIFLI_SDK_PATH") or os.environ.get("SIFLI_SDK") or Path.home() / "SiFli-SDK/v2.5.1")).expanduser()
    cjson = sdk / "external/cJSON-1.7.17"
    if not (cjson / "cJSON.c").is_file():
        raise SystemExit("找不到共享 SDK 的 cJSON；请设置 SIFLI_SDK_PATH 或传入 SDK 路径。")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "rtthread.h").write_text("#include <stdlib.h>\n#include <string.h>\n#define rt_malloc malloc\n#define rt_free free\n#define rt_realloc realloc\n#define rt_memcpy memcpy\n#define rt_memset memset\n")
        (tmp / "shim.c").write_text('''
#include "study_protocol.h"
int decode(const unsigned char *s, int n) {
 struct study_decoder d={0};int accepted=0;
 for(int i=0;i<n;i++){cJSON *r=study_decoder_feed(&d,s[i],0);if(r){accepted++;cJSON_Delete(r);}}
 return accepted;
}
int timeout_test(const unsigned char *s,int n) {
 struct study_decoder d={0};cJSON *r;int count=0;
 study_decoder_feed(&d,'{',0);study_decoder_expire(&d,3000);
 for(int i=0;i<n;i++){r=study_decoder_feed(&d,s[i],3001);if(r){count++;cJSON_Delete(r);}}
 study_decoder_feed(&d,'\\n',3001);
 for(int i=0;i<n;i++){r=study_decoder_feed(&d,s[i],3002);if(r){count++;cJSON_Delete(r);}}
 return count;
}
''')
        lib = tmp / "decoder.dylib"
        subprocess.run(["cc", "-shared", "-fPIC", "-std=c99", "-Wall", "-Wextra", "-Werror",
                        "-I" + str(tmp), "-I" + str(cjson), "-I" + str(ROOT / "firmware/src/link"),
                        str(tmp / "shim.c"), str(ROOT / "firmware/src/link/study_protocol.c"), str(cjson / "cJSON.c"),
                        "-o", str(lib)], check=True)
        dll = ctypes.CDLL(str(lib))
        for name in ("decode", "timeout_test"):
            fn = getattr(dll, name);fn.argtypes = [ctypes.c_char_p, ctypes.c_int];fn.restype = ctypes.c_int
        base = {"v": 1, "type": "request", "session": "s1", "request_id": "r1", "op": "system.hello", "payload": {"text": "中文\n词卡"}}
        valid = encode_frame(base)
        cases = [("valid-utf8", valid), ("fragment-independent-multiple", b"\n" + valid * 3)]
        for name, change in [("float-version", {"v": 1.0}), ("unknown-field", {"extra": 1}),
                             ("missing-operation-id", {"op": "anki.grade"}), ("old-version", {"v": 2}),
                             ("invalid-session", {"session": "bad space"}), ("unknown-operation", {"op": "other"})]:
            cases.append((name, json.dumps({**base, **change}, ensure_ascii=False).encode() + b"\n"))
        cases += [("duplicate-key", valid.replace(b'"v":1', b'"v":1,"v":1')),
                  ("invalid-utf8", valid.replace("中文".encode(), b"\xc0\x80")),
                  ("nul-byte", b"\x00" + valid),
                  ("oversize-recovery", b"x" * 5000 + b"\n" + valid),
                  ("unpaired-surrogate", valid.replace("中文".encode(), b"\\ud800"))]
        for depth in (16, 17):
            nested = 0
            for _ in range(depth): nested = [nested]
            cases.append((f"payload-depth-{depth}", json.dumps({**base, "payload": {"nested": nested}}).encode() + b"\n"))
        exact = {**base, "payload": {"text": ""}}
        exact["payload"]["text"] = "a" * (4096 - len(encode_frame(exact)))
        cases.append(("exact-4096-byte-frame", encode_frame(exact)))
        for name, data in cases:
            expected = len(FrameDecoder().feed(data, now=0))
            actual = dll.decode(data, len(data))
            if expected != actual: raise AssertionError((name, expected, actual))
        assert dll.timeout_test(valid, len(valid)) == 1
        print(f"C decoder: {len(cases) + 1} native checks passed (includes timeout recovery).")


if __name__ == "__main__": main()
