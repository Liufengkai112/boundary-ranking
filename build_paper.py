"""Produce the editable manuscript using the archived text and checked figures."""
import json
import re
from pathlib import Path
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Cm, Pt, RGBColor

ROOT=Path(__file__).resolve().parent
PAPER=ROOT/"paper"
PAPER.mkdir(exist_ok=True)
text=json.loads((ROOT/"paper-content.json").read_text(encoding="utf-8"))
blocks=text["blocks"]
appendix=text["appendix"]
doc=Document()
doc.core_properties.title=text["title"]
doc.core_properties.subject="成对 AUROC 的精确判定与 Spark 运行轨迹验证"
doc.core_properties.author=""
section=doc.sections[0]
section.page_height=Cm(29.7)
section.page_width=Cm(21)
section.left_margin=section.right_margin=Cm(2.1)
section.top_margin=Cm(1.95)
section.bottom_margin=Cm(1.8)
section.header_distance=Cm(.8)
section.footer_distance=Cm(.8)
for name,size,color in [("Normal",10.5,"172928"),("Title",24,"102421"),("Heading 1",17,"195C56"),("Heading 2",12,"244A44")]:
    st=doc.styles[name]
    st.font.name="Microsoft YaHei"
    st.font.size=Pt(size)
    st.font.color.rgb=RGBColor.from_string(color)
    st.element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"),"Microsoft YaHei")
    pf=st.paragraph_format
    pf.space_after=Pt(7)
    pf.space_before=Pt(0)
    pf.line_spacing=1.32
    if name=="Normal":
        pf.line_spacing=Pt(16.0)
        pf.space_after=Pt(5)
    if name!="Normal":st.font.bold=True
    pr=st.element.get_or_add_pPr()
    for tag in ("w:pBdr","w:contextualSpacing"):
        for e in pr.findall(qn(tag)):pr.remove(e)

def link(q,label,url):
    h=OxmlElement("w:hyperlink")
    h.set(qn("r:id"),q.part.relate_to(url,RT.HYPERLINK,is_external=True))
    r=OxmlElement("w:r");pr=OxmlElement("w:rPr")
    color=OxmlElement("w:color");color.set(qn("w:val"),"17695F");pr.append(color)
    r.append(pr);t=OxmlElement("w:t");t.text=label;r.append(t);h.append(r);q._p.append(h)
def rich(q,s):
    for part in re.split(r"(\*\*.*?\*\*|\[[^\]]+\]\(https?://[^)]+\))",s):
        if part.startswith("**") and part.endswith("**"):q.add_run(part[2:-2]).bold=True
        elif (m:=re.fullmatch(r"\[([^\]]+)\]\((https?://[^)]+)\)",part)):link(q,m[1],m[2])
        elif part:q.add_run(part)
    return q

def para(s):
    return rich(doc.add_paragraph(),s)
def heading(s,newpage=False,level=1):
    q=doc.add_paragraph(s,"Heading "+str(level))
    q.paragraph_format.page_break_before=newpage
    return q
def caption(s):
    q=doc.add_paragraph();q.paragraph_format.space_after=Pt(6)
    r=q.add_run(s);r.font.size=Pt(8.8);r.font.color.rgb=RGBColor.from_string("475F59")
    return q
def figure(name,width,description):
    q=doc.add_paragraph();q.alignment=WD_ALIGN_PARAGRAPH.CENTER
    q.paragraph_format.space_after=Pt(1);q.paragraph_format.line_spacing=1
    q.paragraph_format.keep_with_next=True
    q.add_run().add_picture(str(ROOT/"figures"/(name+".png")),width=Cm(width))
    caption(description)
def table(s,widths=None,fs=8.7):
    rows=[[x.strip() for x in line.strip().strip("|").split("|")] for line in s.splitlines() if line.strip()]
    rows=[rows[0],*rows[2:]]
    n=len(rows[0])
    widths=widths or [16.8/n]*n
    tb=doc.add_table(rows=0,cols=n);tb.autofit=False;tb.alignment=WD_TABLE_ALIGNMENT.CENTER
    for col,value in zip(tb.columns,widths):col.width=Cm(value)
    for i,row in enumerate(rows):
        tr=tb.add_row()
        tr._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        for j,(c,v,width) in enumerate(zip(tr.cells,row,widths)):
            c.width=Cm(width);c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            q=c.paragraphs[0];pf=q.paragraph_format;pf.line_spacing=1.07;pf.space_before=Pt(2.3);pf.space_after=Pt(2.3)
            if j:q.alignment=WD_ALIGN_PARAGRAPH.CENTER
            r=q.add_run(v);r.font.size=Pt(fs);r.bold=i==0
            r.font.color.rgb=RGBColor.from_string("FFFFFF" if i==0 else "20352F")
            sh=OxmlElement("w:shd");sh.set(qn("w:fill"),"275C55" if i==0 else ("EAF1EF" if i%2 else "FFFFFF"))
            c._tc.get_or_add_tcPr().append(sh)
    q=doc.add_paragraph();q.paragraph_format.line_spacing=Pt(4);q.paragraph_format.space_after=Pt(1)
def headblock(i,new=True):return heading(blocks[i].lstrip("# "),new)
def equation():
    q=doc.add_paragraph();q.alignment=WD_ALIGN_PARAGRAPH.CENTER
    r=q.add_run("Δ(Y) = AUROC(A, Y) − AUROC(B, Y) = Σₜ∈Y wₜ / [2P(n−P)]")
    r.font.name="Cambria";r.font.size=Pt(13);r.bold=True
def refline(s):
    q=rich(doc.add_paragraph(),s);q.paragraph_format.space_after=Pt(4);q.paragraph_format.line_spacing=1.14
    for r in q.runs:r.font.size=Pt(8.8)

hdr=section.header.paragraphs[0]
hdr.alignment=WD_ALIGN_PARAGRAPH.RIGHT
rr=hdr.add_run("时序异常评测  /  标注边界与检测器排名");rr.font.size=Pt(8);rr.font.color.rgb=RGBColor.from_string("58716C")
ft=section.footer.paragraphs[0];ft.alignment=WD_ALIGN_PARAGRAPH.RIGHT
rr=ft.add_run("标注边界与检测器排名    ·    ");rr.font.size=Pt(8)
field=OxmlElement("w:fldSimple");field.set(qn("w:instr"),"PAGE");ft._p.append(field)
doc.add_paragraph(text["title"],"Title")
caption("精确判定、翻转实例与 Spark 运行轨迹验证")
heading("摘要",level=2)
for i in (1,2,3):para(blocks[i])
headblock(4,False)
for i in (5,6):para(blocks[i])
heading("成对比较的三个尺度",level=2)
table("|比较方式|问题|确认集结果|\n|---|---|---|\n|切换整条轨迹的记录口径|实际采用两个终点定义会否换赢家|6/19 条翻转|\n|允许每个事件选择中间终点|整个有依据的结束范围内能否换赢家|7/19 条可翻转|\n|固定时长并移动事件|每端最多移动 80 秒能否换赢家|9/19 条可翻转|",[5.3,7.1,4.4])
headblock(7)
for i in (8,9):para(blocks[i])
equation()
for i in range(11,16):para(blocks[i])
figure("toy",13.6,"图 1　同一对固定分数，名义窗口、首次平局窗口与首次翻转窗口依次移动。")
headblock(17)
para(blocks[18]);table(blocks[19],[3.6,2.45,2.5,5.3,2.95])
for i in (20,21):para(blocks[i])
heading("开发轨迹核对",level=2);para(blocks[40])
figure("pilot",15.9,"图 2　开发轨迹第 3 个事件。阴影表示根因结束格到已记录延续结束格；下图以根因终点为零，累计两倍中秩差。")
headblock(22)
para(blocks[23])
figure("observed",14.5,"图 3　每个点为一条合格确认轨迹。两轴异号表示切换口径后换了赢家。右图放大原点附近。")
table(blocks[24],[3.3,1.9,1.9,1.9,1.9,2.95,2.95],8.4)
para(blocks[25]);para(blocks[27])
heading("中间终点产生的额外翻转",True)
para(blocks[26])
table(appendix[5],[4.0,4.6,4.7,3.5])
heading("5　扰动半径与基线")
figure("radii",14.0,"图 4　固定 19 条确认轨迹，横轴每格为 5 秒。曲线是所有允许标注下仍严格领先的轨迹比例。")
para(blocks[30]);table(blocks[31],[4.7,2.6,3.3,3.1,3.1],8.4);para(blocks[32])
headblock(33)
table(blocks[34],[3.8,3.0,2.3,2.7,5.0])
para(blocks[35]);para(blocks[36])
for s in text["pate"]:
    table(s,[7.2,4.8,4.8]) if s.startswith("|") else para(s)
para(blocks[37])
headblock(38)
para(blocks[39])
para("从空目录重新解析 34 条 Spark 轨迹与固定版本的 NAB 归档后，输入数组逐项一致。复算得到的 102 行轨迹结果、850 行半径结果、全部已导出窗口及 34 行 PATE 结果与原表一致。运行耗时按次记录。")
for i in (41,42,43):para(blocks[i])
heading("参考文献",level=2)
for s in blocks[45:]:refline(s)
heading("附表　确认集逐轨迹结果",True)
para(appendix[1])
table(appendix[2],[3.45,1.99,1.99,1.99,1.99,2.70,2.69],8.65)
caption("轨迹按应用分组。Δ 的上下界均为在同一套允许标注上的实际分差锐界。")
para(appendix[4].replace("下列三个闭区间","第 5 页反例表所列三个闭区间"))
heading("复现材料",level=2)
para("压缩包中的 inputs/ 保存紧凑观测与事件记录，results/ 保存逐轨迹结果和完整标注，README.md 给出离线复算命令。运行 demo.py 可在同一掩码上独立复分一个实例。")
doc.save(PAPER/"boundary-ranking.docx")
