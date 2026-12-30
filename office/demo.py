"""Fictional documents only. Run actual CLI once per fixture."""
import json,sys,tempfile,subprocess,io,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import accept as a

def build(root):
    lines=['Supply plan','Reserve 12 notebooks.','Keep one spare.']
    source=a.xml(lines)
    # Independently create edit by inserting at the first property closing tag.
    center=source.replace(b'</w:pPr>',b'<w:jc w:val="center"/></w:pPr>',1)
    table=b'<w:tbl><w:tblPr/><w:tblGrid><w:gridCol/></w:tblGrid><w:tr><w:tc><w:p/></w:tc></w:tr></w:tbl>'
    def doc(d,changes=None):return a.pack({**a.PARTS,a.DOC:d,**(changes or {})})
    base,good=doc(source),doc(center)
    stale=doc(center.replace(b'12',b'11'))
    local=b'<Relationship Id="rId2" Type="urn:fixture" Target="styles.xml"/>'
    change=a.PARTS[a.REL].replace(b'</Relationships>',local+b'</Relationships>')
    complex_doc=doc(center.replace(b'<w:sectPr/>',table+b'<w:sectPr/>'))
    cases=[]
    # Each receipt captures actual bytes, except explicit negative controls.
    def add(name,dst,status,reason,score=None,src=base,version=2,rev=1,mutate=''):
        folder=root/name;folder.mkdir()
        gb=a.encode(a.permit('SUPPLY',version,src))
        rb=a.encode(a.receipt(gb,rev,dst))
        gp,rp=a.sha(gb),a.sha(rb)
        if mutate=='forged_version':gb=a.encode(a.permit('SUPPLY',3,src))
        if mutate=='old_grant':
            gb=a.encode(a.permit('SUPPLY',1,src))
            rb=a.encode(a.receipt(gb,rev,dst))
            rp=a.sha(rb)
        if mutate=='other_grant':
            rb=a.encode(a.receipt(a.encode(a.permit('OTHER',version,src)),rev,dst));rp=a.sha(rb)
        if mutate=='bad_receipt':
            rb=a.encode(a.receipt(gb,rev,b'wrong'));rp=a.sha(rb)
        if mutate=='old_revision':
            rb=a.encode(a.receipt(gb,1,dst))
        if mutate=='replaced':rp=a.sha(a.encode(a.receipt(gb,2,good)))
        if mutate=='base_swap':src=stale
        if mutate=='swap':dst=stale
        for path,blob in [('base.docx',src),('delivery.docx',dst),('grant.json',gb),('receipt.json',rb)]:
            if path=='delivery.docx' and mutate=='missing':continue
            if path=='delivery.docx' and mutate=='link':
                (folder/path).symlink_to('base.docx');continue
            (folder/path).write_bytes(blob)
        cases.append([name,gp,rp,status,reason,score])
    add('correct',good,'PASS','only_target_delta',1)
    add('unchanged',base,'REJECT','goal_missing',0)
    add('deleted',doc(center.replace(b'<w:p><w:r><w:t>Reserve 12 notebooks.</w:t></w:r></w:p>',b'')),'REJECT','text_changed',1)
    add('amount',doc(center.replace(b'12',b'21')),'REJECT','text_changed',1)
    for tag,why in [('b','run_style'),('vanish','hidden')]:
        add('body_'+tag,doc(center.replace(b'<w:t>Reserve',b'<w:rPr><w:'+tag.encode()+b'/></w:rPr><w:t>Reserve')),'REJECT',why,1)
    add('also_body',doc(center.replace(b'<w:p><w:r><w:t>Reserve',b'<w:p><w:pPr>'+a.JC.encode()+b'</w:pPr><w:r><w:t>Reserve')),'REJECT','extra_alignment',1)
    add('extra_rel',doc(center,{a.REL:change}),'REJECT','relationship_or_types')
    add('part',doc(center,{'word/placeholder.xml':b'<placeholder/>'}),'REJECT','part_inventory')
    add('damaged',good[:90],'REJECT','broken_zip')
    add('style_only',doc(source,{a.ST:a.STYLE}),'HOLD','style_not_direct',1)
    add('complex',complex_doc,'HOLD','complex_table',1)
    add('already',good,'HOLD','baseline_alignment',src=good)
    add('incomparable',good,'HOLD','unsupported_base',src=doc(source.replace(b'<w:sectPr/>',table+b'<w:sectPr/>')))
    add('rewritten',doc(center.replace(b'/>',b' />')),'HOLD','other_rewrite',1)
    # Alternative histories, never aggregate these as multiple tasks.
    add('revision2',good,'PASS','only_target_delta',1,rev=2)
    add('revision2_bad',stale,'REJECT','text_changed',1,rev=2)
    add('revision2_replaced',stale,'REJECT','anchor_mismatch',rev=2,mutate='replaced')
    for name,reason in [('old_revision','anchor_mismatch'),('forged_version','anchor_mismatch'),
                        ('old_grant','anchor_mismatch'),('other_grant','receipt_or_delivery'),
                        ('bad_receipt','receipt_or_delivery'),('base_swap','grant_or_input'),
                        ('swap','receipt_or_delivery'),('missing','unreadable_ValueError'),
                        ('link','unreadable_OSError')]:
        add(name,good,'HOLD' if name in ('missing','link') else 'REJECT',reason,
            rev=2 if name=='old_revision' else 1,mutate=name)
    (root/'cases.json').write_text(json.dumps(cases,indent=1)+'\n')
    return cases

def run(root):
    cases=build(root)
    records=[]
    for name,g,r,status,why,osw in cases:
        proc=subprocess.run([sys.executable,'-I','-B',str(HERE/'accept.py'),name,g,r],
                            capture_output=True,cwd=root,timeout=10)
        result=json.loads(proc.stdout)
        got=[result['status'],result['reason'],result['osworld'],proc.returncode]
        want=[status,why,osw,{'PASS':0,'REJECT':1,'HOLD':2}[status]]
        if got!=want or result['work_closed'] or result['human_accepted'] is not None:
            raise ValueError((name,got,want))
        if got[0]=='PASS':
            # Check without using acceptance XML builder.
            from docx import Document
            from docx.enum.text import WD_ALIGN_PARAGRAPH
            d=Document(root/name/'delivery.docx')
            if [p.text for p in d.paragraphs]!=['Supply plan','Reserve 12 notebooks.','Keep one spare.'] or d.paragraphs[0].alignment!=WD_ALIGN_PARAGRAPH.CENTER:
                raise ValueError('independent readback')
        print(name,status,why,osw)
        records.append(dict(case=name,exit=proc.returncode,**result))
    (root/'results.json').write_text(json.dumps(records,sort_keys=True,indent=2)+'\n')
    print('CLI expectations met',len(records),'PASS/REJECT/HOLD',*[sum(row['status']==s for row in records) for s in ('PASS','REJECT','HOLD')])
if __name__=='__main__':
    if len(sys.argv)==1:
        with tempfile.TemporaryDirectory() as tmp:run(Path(tmp))
    elif len(sys.argv)==2 and sys.argv[1]=='save':
        out=Path('exercise');out.mkdir();run(out)
    else:raise SystemExit('usage: demo.py [save]')
