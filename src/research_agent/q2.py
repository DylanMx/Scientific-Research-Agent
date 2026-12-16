"""Optional local one-question Q2 smoke test. No web route or key stored."""
from pathlib import Path
import argparse,contextlib,sqlite3,time,sys,os,hashlib,json,secrets
import httpx
from .contracts import require,digest,dump,strict
from .service.journal import MODEL,PRICE,HOST,contract_hash,cost,reservation
from .gateway import payload,decode
Q='Poisson 数值基准采用什么边界条件？'
SOURCE='7cdbb68b62c9f31aaf2d09ec84d66a8c8d748b6de22f2df572de3f8b99b18f22'
HOLD=210329600

def body():
    p=Path('data/public_corpus/poisson.md')
    raw=p.read_bytes()
    require(hashlib.sha256(raw).hexdigest()==SOURCE,'SOURCE')
    paragraph=raw.decode('utf8').replace('\r\n','\n').split('\n\n')[1].strip()
    return payload([{'role':'system','content':'仅从下面资料摘录连续原句。输出 json 对象，只有 answer 和 source 两个字符串，source 必须是 poisson/v1/para1。\n'+paragraph},
                    {'role':'user','content':Q}]),paragraph

def home():
    base=Path.home().resolve()
    p=base/'.scientific-research-agent-q2'
    require(p.resolve()==p and not p.is_symlink() and not getattr(p,'is_junction',lambda:False)(),'PRIVATE_ROOT')
    return p

def check_root(root):
    require(root.is_dir() and not root.is_symlink() and root.resolve()==root and not getattr(root,'is_junction',lambda:False)(),'ROOT')
    if os.name!='nt':
        require(root.stat().st_uid==os.getuid() and root.stat().st_mode&0o077==0,'PRIVATE_PERMISSIONS')
    for child in root.iterdir():
        require(child.is_file() and not child.is_symlink() and child.stat().st_nlink==1,'UNTRUSTED_ENTRY')

def init(root,fixture=False):
    require(fixture or root==home(),'ROOT')
    root.mkdir(mode=0o700)
    check_root(root)
    with contextlib.closing(sqlite3.connect(root/'user.sqlite'))as c,c:
        c.execute('CREATE TABLE authority(id INTEGER PRIMARY KEY CHECK(id=1),principal TEXT,location TEXT,kind TEXT,price TEXT)')
        c.execute('INSERT INTO authority VALUES(1,?,?,?,?)',(secrets.token_hex(16),digest(str(root)),'MOCK' if fixture else 'USER',PRICE))
        c.execute('CREATE TABLE requests(logical TEXT PRIMARY KEY,build TEXT,created INTEGER,expires INTEGER,cap INTEGER,request_digest TEXT,status TEXT,held INTEGER,known INTEGER,reply TEXT,sha TEXT)')
        c.execute('CREATE UNIQUE INDEX one_operation ON requests((1))')

@contextlib.contextmanager
def tx(root,fixture):
    check_root(root)
    require(fixture or root==home(),'ROOT')
    p=root/'user.sqlite'
    require(p.is_file() and p.stat().st_nlink==1,'MISSING_STORE')
    with contextlib.closing(sqlite3.connect(p.as_uri()+'?mode=rw',uri=True))as c,c:
        c.execute('PRAGMA synchronous=FULL')
        c.execute('BEGIN IMMEDIATE')
        auth=c.execute('SELECT * FROM authority').fetchall()
        require(len(auth)==1 and auth[0][2:]==(digest(str(root)),'MOCK' if fixture else 'USER',PRICE),'WRONG_ACCOUNT')
        yield c,auth[0][1]

def validate(raw):
    r=strict(raw,131072)
    require(r.get('model')==MODEL,'MODEL')
    known=cost(r.get('usage'),768)
    require(known<=HOLD,'LIMIT')
    return r,known

def receipt(root,fixture=False):
    with tx(root,fixture)as (c,principal):
        rows=c.execute('SELECT * FROM requests').fetchall()
        require(len(rows)==1 and rows[0][6]=='SETTLED','NO_SETTLED_RECEIPT')
        logical,build,created,expires,cap,h,status,held,known,raw,checksum=rows[0]
        req,paragraph=body()
        require(build==contract_hash() and h==digest(req) and logical==digest([principal,build,h,created,expires,cap,PRICE])
                and not held and digest(raw)==checksum,'RECEIPT_DRIFT')
        r,amount=validate(raw)
        require(amount==known and known<=cap,'ACCOUNTING')
        a=strict(decode(r)['content'],8192)
        require(set(a)=={'answer','source'} and a['source']=='poisson/v1/para1' and type(a['answer'])is str
                and 'Dirichlet' in a['answer'] and '边界' in a['answer'] and a['answer']in paragraph,'UNSUPPORTED_ANSWER')
        return dict(question=Q,**a,request=h,known_e8=known,usage=r['usage'],receipt=checksum,mode='MOCK'if fixture else 'Q2')

def execute(root,cap,expires,*,transport=None,key=None,observer=lambda x:None):
    fixture=transport is not None
    require((fixture and type(transport)is httpx.MockTransport and not key)or
            (not fixture and root==home() and key and not os.getenv('CI')),'DISABLED')
    req,_=body()
    start=int(time.time())
    require(type(cap)is int and HOLD<=cap<=500000000 and type(expires)is int and start<expires<=start+900,'LIMIT')
    build=contract_hash()
    h=digest(req)
    with tx(root,fixture)as (c,principal):
        require(c.execute('SELECT count(*) FROM requests').fetchone()[0]==0 and not (root/'STOP').exists(),'ALREADY_USED_OR_STOPPED')
        require(reservation(req)==HOLD and cap>=HOLD,'RESERVE')
        logical=digest([principal,build,h,start,expires,cap,PRICE])
        c.execute('INSERT INTO requests VALUES(?,?,?,?,?,?,?,?,?,?,?)',(logical,build,start,expires,cap,h,'POSSIBLY_SENT',HOLD,0,None,None))
    observer('reserved')
    try:
        with tx(root,fixture)as (c,current):
            require(principal==current and c.execute('SELECT logical,status,held,request_digest FROM requests').fetchall()==[(logical,'POSSIBLY_SENT',HOLD,h)],'RESERVATION')
        with httpx.Client(timeout=35,transport=transport,trust_env=False,follow_redirects=False)as client:
            require(not (root/'STOP').exists()and start<=time.time()<expires and contract_hash()==build and digest(body()[0])==h,'REVOKED')
            headers={'Content-Type':'application/json'}
            if not fixture:headers['Authorization']='Bearer '+key
            r=client.post(HOST,headers=headers,content=dump(req).encode())
            require(r.status_code==200,'PROVIDER')
            raw=r.content.decode('utf8')
            _,amount=validate(raw)
        with tx(root,fixture)as (c,current):
            require(current==principal and c.execute("UPDATE requests SET status='SETTLED',held=0,known=?,reply=?,sha=? WHERE logical=? AND status='POSSIBLY_SENT' AND held=?",
                    (amount,raw,digest(raw),logical,HOLD)).rowcount==1,'RESERVATION')
    except BaseException:
        with tx(root,fixture)as (c,current):
            c.execute("UPDATE requests SET status='UNKNOWN_CHARGE' WHERE logical=? AND status='POSSIBLY_SENT'",(logical,))
        raise RuntimeError('UNKNOWN_CHARGE')from None
    observer('settled')
    return receipt(root,fixture)

def main():
    parser=argparse.ArgumentParser(description='One local evidence-backed request. Default is offline.')
    parser.add_argument('action',choices=['init','plan','send','receipt'],nargs='?',default='plan')
    parser.add_argument('--cap-e8',type=int)
    parser.add_argument('--expires',type=int)
    argv=parser.parse_args()
    d=home()
    if argv.action=='plan':print(dump(dict(model=MODEL,price=PRICE,url=HOST,question=Q,data=body()[1],limit=1,hold_e8=HOLD)));return
    if argv.action=='init':init(d);return
    if argv.action=='receipt':print(dump(receipt(d)));return
    require(sys.stdin.isatty() and sys.stderr.isatty() and not os.getenv('CI') and argv.cap_e8 and argv.expires,'INTERACTIVE_ONLY')
    print(dump(dict(url=HOST,model=MODEL,price=PRICE,question=Q,data=body()[1],cap_e8=argv.cap_e8,expires=argv.expires)))
    require(input('One paid request, verified terms and price. Type AUTHORIZE Q2 ONCE: ')=='AUTHORIZE Q2 ONCE','CANCELLED')
    import getpass,warnings
    with warnings.catch_warnings():
        warnings.simplefilter('error',getpass.GetPassWarning)
        key=getpass.getpass('DeepSeek API key: ')
    try:print(dump(execute(d,argv.cap_e8,argv.expires,key=key)))
    finally:del key
if __name__=='__main__':main()
