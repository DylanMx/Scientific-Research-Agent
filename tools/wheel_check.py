"""Verify the installed distribution without checkout imports or a provider key."""
from pathlib import Path
import sys,sysconfig,os,subprocess,tempfile,hashlib,importlib.metadata as meta
def main():
    if not sys.flags.isolated or os.environ.get("DEEPSEEK_API_KEY"):
        raise SystemExit("Use python -I with no API key")
    site=Path(sysconfig.get_paths()['purelib']).resolve()
    dist=meta.distribution('scientific-research-agent')
    if dist.version!='1.0.0rc1+portfolio.1':raise ValueError('version')
    with tempfile.TemporaryDirectory() as d:
        script="from pathlib import Path;import research_agent as r;print(Path(r.__file__).resolve())"
        path=Path(subprocess.check_output([sys.executable,'-I','-X','utf8','-c',script],cwd=d,encoding='utf8').strip())
        if not path.is_relative_to(site):raise ValueError('shadowed import')
        subprocess.run([sys.executable,'-I','-m','research_agent','--help'],cwd=d,check=True)
        executable=Path(sysconfig.get_path('scripts'))/('research-agent.exe' if os.name=='nt' else 'research-agent')
        subprocess.run([str(executable),'--help'],cwd=d,check=True)
    import base64
    checked=0
    for f in dist.files:
        if not f.hash:continue
        p=Path(dist.locate_file(f))
        if f.hash.mode!='sha256' or base64.urlsafe_b64encode(hashlib.sha256(p.read_bytes()).digest()).decode().rstrip('=')!=f.hash.value:raise ValueError(str(f))
        checked+=1
    if checked<10:raise ValueError('missing RECORD')
    print(dist.version,path,checked)
if __name__=='__main__':main()
