"""P140.1. Linux offline snapshot, generated micro-DOCX only."""
import hashlib,io,json,os,re,stat,sys,zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape
HERE=Path(__file__).resolve().parent
def sha(b):return hashlib.sha256(b).hexdigest()
METRIC='18d747f4283429948c33e30da23056e4671d236f4cd60df25b9bdd26007ee6e9'
SCOPE='P140.1'
DOC='word/document.xml'
ST='word/styles.xml'
REL='word/_rels/document.xml.rels'
W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
R='http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
P='http://schemas.openxmlformats.org/package/2006/relationships'
HEAD='<w:pStyle w:val="Heading1"/>'
JC='<w:jc w:val="center"/>'
PARTS={
'[Content_Types].xml':b'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>',
'_rels/.rels':f'<Relationships xmlns="{P}"><Relationship Id="rId1" Type="{R}officeDocument" Target="word/document.xml"/></Relationships>'.encode(),
REL:f'<Relationships xmlns="{P}"><Relationship Id="rId1" Type="{R}styles" Target="styles.xml"/></Relationships>'.encode(),
ST:f'<w:styles xmlns:w="{W}"><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style><w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/></w:style></w:styles>'.encode()}
STYLE=PARTS[ST].replace(b'<w:basedOn w:val="Normal"/>',f'<w:basedOn w:val="Normal"/><w:pPr>{JC}</w:pPr>'.encode())
def pack(parts):
    f=io.BytesIO()
    with zipfile.ZipFile(f,'w',compression=zipfile.ZIP_STORED) as z:
        for key in sorted(parts):
            m=zipfile.ZipInfo(key);m.create_system=3;m.external_attr=0o100600<<16
            z.writestr(m,parts[key])
    return f.getvalue()
def xml(lines):
    if not 2<=len(lines)<=16 or not all(re.fullmatch('[A-Za-z0-9 ,.?!-]{1,128}',s) and s.strip()==s for s in lines):
        raise ValueError('unsupported_text')
    ps=''.join('<w:p>'+('<w:pPr>'+HEAD+'</w:pPr>' if i==0 else '')+
               '<w:r><w:t>'+escape(s)+'</w:t></w:r></w:p>' for i,s in enumerate(lines))
    return f'<w:document xmlns:w="{W}"><w:body>{ps}<w:sectPr/></w:body></w:document>'.encode()
def encode(d):return (json.dumps(d,sort_keys=True,separators=(',',':'))+'\n').encode()
def permit(task,v,base):
    return dict(task=task,version=v,source=sha(base),scope=SCOPE,action='direct_center_first_only')
def receipt(grant,rev,out):
    return dict(grant=sha(grant),revision=rev,delivery=sha(out))
def one(folder):
    if not re.fullmatch('[A-Za-z0-9_-]{1,64}',folder):raise ValueError('unsafe_name')
    flags=os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK
    fd=os.open(folder,flags|os.O_DIRECTORY)
    try:
        names={'grant.json','receipt.json','base.docx','delivery.docx'}
        if set(os.listdir(fd))!=names:raise ValueError('file_set')
        blobs={}
        for n in names:
            with os.fdopen(os.open(n,flags,dir_fd=fd),'rb') as f:
                s=os.fstat(f.fileno())
                if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or s.st_size>65536:raise ValueError('unsafe_file')
                blobs[n]=f.read(65537)
                if len(blobs[n])!=s.st_size:raise ValueError('unstable')
        return blobs
    finally:os.close(fd)
class Verdict(Exception):pass
def stop(code,why):raise Verdict(code,why)
def unpack(raw,base=False):
    def reject(why):stop('HOLD' if base else 'REJECT',why)
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            names=z.namelist()
            if len(names)!=len(set(names)):reject('duplicate_member')
            if set(names)!=set(PARTS)|{DOC}:reject('part_inventory')
            if any(i.compress_type!=0 or i.flag_bits or i.file_size>16384 or i.file_size!=i.compress_size for i in z.infolist()):
                stop('HOLD','unsupported_zip')
            parts={n:z.read(n) for n in names}
    except (zipfile.BadZipFile,EOFError,RuntimeError,NotImplementedError):
        reject('broken_zip')
    if pack(parts)!=raw:stop('HOLD','zip_rewrite')
    for n in (REL,'_rels/.rels','[Content_Types].xml'):
        if parts[n]!=PARTS[n]:reject('relationship_or_types')
    if parts[ST] not in (PARTS[ST],STYLE):reject('style_part_change')
    return parts
def parse(data):
    # Only a tiny ASCII vocabulary before any XML parser or metric is invoked.
    if len(data)>12000 or data.count(b'<')>220 or not re.fullmatch(rb'[A-Za-z0-9.:/ _="<>?!,-]+',data) or b'<!' in data or b'<?' in data:
        stop('HOLD','unsupported_xml')
    try:t=ET.fromstring(data)
    except ET.ParseError:stop('HOLD','unreadable_xml')
    names={'document','body','p','pPr','pStyle','jc','r','t','sectPr','rPr','b','vanish','tbl','tr','tc','tblGrid','gridCol','tblPr'}
    for e in t.iter():
        if e.tag not in {'{'+W+'}'+k for k in names} or not set(e.attrib)<={'{'+W+'}val'}:
            stop('HOLD','unsupported_node')
    return t
def texts(t):
    return [p.text for p in t.iter('{'+W+'}t')]
def run(folder,gpin,rpin,out):
    files=one(folder)
    gb,rb,src,dst=[files[n] for n in ('grant.json','receipt.json','base.docx','delivery.docx')]
    out.update(actual={n:sha(v) for n,v in files.items()})
    if not all(re.fullmatch('[0-9a-f]{64}',s) for s in (gpin,rpin)):stop('HOLD','anchor_missing')
    out.update(expected_grant=gpin,expected_receipt=rpin)
    if sha(gb)!=gpin or sha(rb)!=rpin:stop('REJECT','anchor_mismatch')
    g,r=json.loads(gb),json.loads(rb)
    if not isinstance(g,dict) or not isinstance(r,dict):stop('REJECT','schema')
    if not re.fullmatch('[A-Z][A-Z0-9_-]{0,30}',g['task']) or not all(type(v)==int and v>0 for v in [g['version'],r['revision']]):
        stop('REJECT','identity')
    if gb!=encode(permit(g['task'],g['version'],src)):stop('REJECT','grant_or_input')
    if rb!=encode(receipt(gb,r['revision'],dst)):stop('REJECT','receipt_or_delivery')
    out.update(task=g['task'],version=g['version'],revision=r['revision'])
    a=unpack(src,True)
    s=parse(a[DOC])
    if a[ST]==STYLE or s.find('.//{'+W+'}jc') is not None:stop('HOLD','baseline_alignment')
    if a[DOC]!=xml(texts(s)):stop('HOLD','unsupported_base')
    b=unpack(dst)
    out['changed_parts']=sorted(n for n in a if a[n]!=b[n])
    t=parse(b[DOC])
    if sha((HERE/'metric.py').read_bytes())!=METRIC:stop('HOLD','metric_untrusted')
    sys.path.insert(0,str(HERE))
    from metric import is_first_line_centered
    out['osworld']=is_first_line_centered(io.BytesIO(dst))
    if t.find('.//{'+W+'}tbl') is not None:stop('HOLD','complex_table')
    if t.find('.//{'+W+'}vanish') is not None:stop('REJECT','hidden')
    if texts(s)!=texts(t):stop('REJECT','text_changed')
    if b[ST]==STYLE:stop('HOLD','style_not_direct')
    if b[DOC]==a[DOC]:stop('REJECT','goal_missing')
    if any(t.find('.//{'+W+'}'+k) is not None for k in ['rPr','b']):stop('REJECT','run_style')
    expected=a[DOC].replace(HEAD.encode(),(HEAD+JC).encode(),1)
    if b[DOC]!=expected:
        if len(t.findall('.//{'+W+'}jc'))>1:stop('REJECT','extra_alignment')
        stop('HOLD','other_rewrite')
    if out['osworld']!=1:stop('HOLD','metric_disagrees')
    stop('PASS','only_target_delta')
if __name__=='__main__':
    out=dict(profile=SCOPE,kind='synthetic',human_accepted=None,model=None,cost=None,
             work_closed=False,osworld=None,metric_sha256=METRIC,checker=sha(Path(__file__).read_bytes()))
    try:run(*sys.argv[1:],out)
    except Verdict as e:out['status'],out['reason']=e.args
    except Exception as e:out.update(status='HOLD',reason='unreadable_'+type(e).__name__)
    print(json.dumps(out,sort_keys=True))
    sys.exit({'PASS':0,'REJECT':1,'HOLD':2}[out['status']])
