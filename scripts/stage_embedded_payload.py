"""Pack the exact approved-manifest payload without IDE archive filtering."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

def stage(source,output):
    manifest=source/"embedded-manifest.json"
    m=json.loads(manifest.read_text(encoding="utf-8"))
    output.mkdir(parents=True,exist_ok=True)
    if any(output.iterdir()):raise ValueError("Output must be empty")
    with zipfile.ZipFile(output/"embedded-payload.zip","w",compression=zipfile.ZIP_DEFLATED) as z:
        z.write(manifest,"embedded-manifest.json")
        for name,meta in sorted(m["files"].items()):
            p=source/name
            if not p.is_file() or p.stat().st_size!=meta["size"] or hashlib.sha256(p.read_bytes()).hexdigest()!=meta["sha256"]:
                raise ValueError("Payload changed after build: "+name)
            z.write(p,name)
    shutil.copyfile(manifest,output/"embedded-manifest.json")
    print("Staged single embedded payload archive")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();stage(a.source,a.output)
