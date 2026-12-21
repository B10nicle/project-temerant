import Foundation
import AppKit
import CoreText
import CoreGraphics
import PDFKit

struct Block: Decodable { let kind: String; let text: String }
struct Chapter: Decodable { let id: String; let title: String; let blocks: [Block] }
struct Book: Decodable { let title: String; let notice: String; let chapters: [Chapter] }
let args = CommandLine.arguments
guard args.count >= 3 else { fatalError("usage: build_pdf book.json output.pdf [cover.jpg]") }
let book = try JSONDecoder().decode(Book.self, from: Data(contentsOf: URL(fileURLWithPath: args[1])))
let output = URL(fileURLWithPath: args[2])
let W: CGFloat = 419.53, H: CGFloat = 595.28 // A5, points
let inner: CGFloat = 46, outer: CGFloat = 37, top: CGFloat = 46, bottom: CGFloat = 43
let tw = W-inner-outer, th = H-top-bottom
let bodyFont = NSFont(name: "Georgia", size: 10.5)!
let italicFont = NSFont(name: "Georgia-Italic", size: 10.5) ?? bodyFont
let headFont = NSFont(name: "Georgia", size: 16)!
let smallFont = NSFont(name: "Georgia", size: 8.5)!
let black = NSColor(calibratedWhite:0.08, alpha:1)
let quiet = NSColor(calibratedWhite:0.35, alpha:1)
let parts: [String:String] = ["001":"Часть первая. Второй голос","021":"Часть вторая. Право прохода","043":"Часть третья. Дом на два берега","067":"Часть четвёртая. За час до колокола","091":"Часть пятая. Человек, которого не было","113":"Часть шестая. Собственной рукой"]

func style(_ kind: String, _ first: Bool) -> NSParagraphStyle {
    let p=NSMutableParagraphStyle()
    p.minimumLineHeight=14.1; p.maximumLineHeight=14.1
    p.alignment = .justified
    p.firstLineHeadIndent = first ? 0 : 11
    p.paragraphSpacing = 1.1
    if kind=="break" { p.alignment = .center; p.firstLineHeadIndent=0; p.paragraphSpacingBefore=8; p.paragraphSpacing=8 }
    if kind=="verse" { p.alignment = .left; p.firstLineHeadIndent=23; p.headIndent=23; p.paragraphSpacing=0 }
    return p
}
func attributed(_ chapter: Chapter) -> NSAttributedString {
    let a=NSMutableAttributedString()
    var previous="break"
    for (i,b) in chapter.blocks.enumerated() {
        let font = (b.kind=="italic" || b.kind=="verse") ? italicFont : bodyFont
        let text=(i==chapter.blocks.count-1) ? b.text : b.text+"\n"
        a.append(NSAttributedString(string:text,attributes:[.font:font,.foregroundColor:black,.paragraphStyle:style(b.kind,previous=="break")]))
        previous=b.kind
    }
    return a
}
func rectangular(_ f:CGRect) -> CGPath { CGPath(rect:f,transform:nil) }
func bodyFrame(_ setter:CTFramesetter, _ start:Int, _ first:Bool, _ x:CGFloat, _ length:Int = 0) -> CTFrame {
    let heading:CGFloat = first ? 72 : 0
    return CTFramesetterCreateFrame(setter,CFRange(location:start,length:length),rectangular(CGRect(x:x,y:bottom,width:tw,height:th-heading)),nil)
}
func pagination(_ a:NSAttributedString) -> [Int] {
    let fs=CTFramesetterCreateWithAttributedString(a)
    var starts=[Int](), pos=0
    while pos<a.length {
        starts.append(pos)
        let frame=bodyFrame(fs,pos,pos==0,inner)
        let range=CTFrameGetVisibleStringRange(frame)
        guard range.length>0 else { fatalError("unplaced text at \(pos)") }
        var cut=pos+range.length
        // Prevent one-line paragraph fragments at page boundaries.
        if cut<a.length {
            let ns=a.string as NSString
            let para=ns.paragraphRange(for:NSRange(location:cut-1,length:1))
            let paraEnd=NSMaxRange(para)
            if cut<paraEnd {
                let lines=CTFrameGetLines(frame) as! [CTLine]
                let inside=lines.map{CTLineGetStringRange($0)}.filter{$0.location>=para.location}
                let next=bodyFrame(fs,cut,false,inner)
                let nextLines=CTFrameGetLines(next) as! [CTLine]
                if let firstNext=nextLines.first,let last=inside.last {
                    let r=CTLineGetStringRange(firstNext)
                    let orphan=inside.count==1 && para.location>pos
                    let widow=r.location+r.length>=paraEnd
                    if orphan { cut=para.location }
                    else if widow {
                        let candidate=inside.count==2 && para.location>pos ? para.location:last.location
                        if candidate>pos { cut=candidate }
                    }
                }
            }
        }
        precondition(cut>pos)
        pos=cut
    }
    return starts
}
struct PageEntry { let title:String; let page:Int; let part:Bool }
var starts:[[Int]]=[]; var texts:[NSAttributedString]=[]
for c in book.chapters {let a=attributed(c);texts.append(a);starts.append(pagination(a))}
let hasCover = args.count>3 && FileManager.default.fileExists(atPath:args[3])
let entriesCount = book.chapters.count + parts.count
let entriesPerPage=31
let tocCount=(entriesCount+entriesPerPage-1)/entriesPerPage
var pageNumber=(hasCover ? 1:0)+2+tocCount
var entries=[PageEntry]()
for (i,c) in book.chapters.enumerated() {
    if let p=parts[c.id] {pageNumber+=1;entries.append(PageEntry(title:p,page:pageNumber,part:true))}
    entries.append(PageEntry(title:c.title,page:pageNumber+1,part:false))
    pageNumber+=starts[i].count
}
var media=CGRect(x:0,y:0,width:W,height:H)
let info: [CFString:Any] = [kCGPDFContextTitle:book.title,kCGPDFContextSubject:book.notice]
guard let context=CGContext(output as CFURL, mediaBox:&media, info as CFDictionary) else {fatalError("PDF context")}
var n=0
func begin() { context.beginPDFPage(nil);n+=1;context.setFillColor(NSColor.white.cgColor);context.fill(media) }
func end() {context.endPDFPage()}
func line(_ s:String,font:NSFont,color:NSColor=black,x:CGFloat,y:CGFloat,align:NSTextAlignment = .left,width:CGFloat=tw) {
    let a=NSAttributedString(string:s,attributes:[.font:font,.foregroundColor:color])
    let l=CTLineCreateWithAttributedString(a);let w=CGFloat(CTLineGetTypographicBounds(l,nil,nil,nil))
    let xx=align == .center ? x+(width-w)/2 : align == .right ? x+width-w : x
    context.textPosition=CGPoint(x:xx,y:y);CTLineDraw(l,context)
}
func centerWrapped(_ s:String, font:NSFont, y:CGFloat, height:CGFloat, color:NSColor=black) {
    let p=NSMutableParagraphStyle();p.alignment = .center;p.lineSpacing=3
    let a=NSAttributedString(string:s,attributes:[.font:font,.foregroundColor:color,.paragraphStyle:p])
    let fs=CTFramesetterCreateWithAttributedString(a)
    let f=CTFramesetterCreateFrame(fs,CFRange(location:0,length:0),rectangular(CGRect(x:n%2==1 ? inner:outer,y:y,width:tw,height:height)),nil)
    precondition(CTFrameGetVisibleStringRange(f).length == a.length, "Heading clipped: \(s)")
    CTFrameDraw(f,context)
}
func footer() {line(String(n),font:smallFont,color:quiet,x:0,y:24,align:.center,width:W)}
if hasCover, let image=NSImage(contentsOfFile:args[3]), let cg=image.cgImage(forProposedRect:nil,context:nil,hints:nil) {
    begin()
    let scale=min(W/CGFloat(cg.width),H/CGFloat(cg.height))
    let w=CGFloat(cg.width)*scale,h=CGFloat(cg.height)*scale
    context.draw(cg,in:CGRect(x:(W-w)/2,y:(H-h)/2,width:w,height:h))
    end()
}
begin()
centerWrapped(book.title.uppercased(),font:NSFont(name:"Georgia",size:26)!,y:307,height:110)
line("ХРОНИКА УБИЙЦЫ КОРОЛЯ",font:smallFont,x:0,y:279,align:.center,width:W)
line("ДЕНЬ ТРЕТИЙ",font:headFont,x:0,y:249,align:.center,width:W)
end()
begin();centerWrapped(book.notice,font:bodyFont,y:290,height:85,color:quiet)
centerWrapped("Пробное издание · декабрь 2026",font:smallFont,y:230,height:30,color:quiet);end()
for j in 0..<tocCount {
    begin()
    line(j==0 ? "Оглавление":"Оглавление · продолжение",font:headFont,x:inner,y:H-top-10)
    var y=H-top-37
    for e in entries.dropFirst(j*entriesPerPage).prefix(entriesPerPage) {
        let f=e.part ? NSFont(name:"Georgia-Bold",size:9.1)! : smallFont
        line(e.title,font:f,x:inner+(e.part ? 0 : 8),y:y)
        line(String(e.page),font:smallFont,x:W-outer-30,y:y,align:.right,width:30)
        y-=15.0
    }
    footer();end()
}
var written=0
for (i,c) in book.chapters.enumerated() {
    if let part=parts[c.id] {
        begin();let pieces=part.split(separator:".",maxSplits:1).map{String($0).trimmingCharacters(in:.whitespaces)}
        line(pieces[0].uppercased(),font:smallFont,color:quiet,x:0,y:365,align:.center,width:W)
        centerWrapped(pieces.count>1 ? pieces[1]:part,font:NSFont(name:"Georgia",size:24)!,y:245,height:100);end()
    }
    let a=texts[i],setter=CTFramesetterCreateWithAttributedString(a)
    for (j,start) in starts[i].enumerated() {
        begin()
        let x=n%2==1 ? inner:outer
        if j==0 {
            centerWrapped(c.title,font:headFont,y:H-top-61,height:58)
        }
        let next=(j+1<starts[i].count) ? starts[i][j+1] : a.length
        let frame=bodyFrame(setter,start,j==0,x,next-start)
        let len=CTFrameGetVisibleStringRange(frame).length
        precondition(start+len==next,"Pagination changed")
        written+=len
        CTFrameDraw(frame,context)
        footer();end()
    }
    if i%20==0 {print("Chapter \(c.id), page \(n)")}
}
context.closePDF()
precondition(written==texts.reduce(0){$0+$1.length})
guard let pdf=PDFDocument(url:output),pdf.pageCount==n else {fatalError("PDF verification failed")}
for idx in [0,min(2,n-1),min(8,n-1),n/2,n-1] {
    guard let p=pdf.page(at:idx) else {fatalError("Missing page")}
    let thumb=p.thumbnail(of:CGSize(width:650,height:922),for:.mediaBox)
    if let tiff=thumb.tiffRepresentation,let rep=NSBitmapImageRep(data:tiff),let png=rep.representation(using:.png,properties:[:]) {
        try png.write(to:output.deletingLastPathComponent().appendingPathComponent("sample-\(idx+1).png"))
    }
}
print("Verified PDF: \(n) pages, \(written) UTF-16 units drawn, expected \(texts.reduce(0){$0+$1.length})")
