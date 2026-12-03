"""Verify compiled target metadata, not runtime compatibility."""
from pathlib import Path
import io
import sys
import xml.etree.ElementTree as ET
import zipfile
from package_artifacts import verify_intellij, only, require

def verify(branch, major):
    root=Path(__file__).resolve().parents[1]
    artifact=only((root/"ide/intellij/target").glob("*-plugin.zip"))
    verify_intellij(artifact)
    with zipfile.ZipFile(artifact) as outer:
        for name in outer.namelist():
            if not name.endswith(".jar"):continue
            with zipfile.ZipFile(io.BytesIO(outer.read(name))) as jar:
                if "META-INF/plugin.xml" not in jar.namelist():continue
                xml=ET.fromstring(jar.read("META-INF/plugin.xml"))
                if xml.findtext("id")!="dev.atof.intellij.selection":continue
                require(xml.find("idea-version").attrib=={"since-build":branch,"until-build":branch+".*"},"Wrong plugin build range")
                classes=[n for n in jar.namelist() if n.startswith("dev/atof/") and n.endswith(".class")]
                require(bool(classes),"Missing compiled classes")
                for cls in classes:
                    data=jar.read(cls)
                    require(data[:4]==b"\xca\xfe\xba\xbe" and int.from_bytes(data[6:8],"big")==major,"Wrong Java bytecode target")
                print(f"Verified descriptor {branch}–{branch}.* and {len(classes)} classes (major {major})")
                return
    raise ValueError("ATOF plugin descriptor missing")

if __name__=="__main__":verify(sys.argv[1],int(sys.argv[2]))
