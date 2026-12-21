import Foundation
import AppKit
import PDFKit
struct Page: Codable { let number: Int; let width: CGFloat; let height: CGFloat; let text: String }
let input = URL(fileURLWithPath: CommandLine.arguments[1])
let dir = URL(fileURLWithPath: CommandLine.arguments[2])
guard let pdf = PDFDocument(url: input) else { fatalError("PDF unreadable") }
var result = [Page]()
for i in 0..<pdf.pageCount {
    guard let p = pdf.page(at:i) else { fatalError("Missing page") }
    let b = p.bounds(for:.mediaBox)
    let ordered = p.selection(for:b)?.selectionsByLine().sorted { $0.bounds(for:p).midY > $1.bounds(for:p).midY }.compactMap { $0.string }.joined(separator:"\n") ?? ""
    result.append(Page(number:i+1,width:b.width,height:b.height,text:i >= 8 ? ordered : (p.string ?? "")))
    if i < 10 || i == pdf.pageCount-1 {
        let thumb=p.thumbnail(of:CGSize(width:650,height:922),for:.mediaBox)
        if let tiff=thumb.tiffRepresentation,let rep=NSBitmapImageRep(data:tiff),let png=rep.representation(using:.png,properties:[:]) {
            try png.write(to: dir.appendingPathComponent("audit-page-\(i+1).png"))
        }
    }
}
struct TOCRow: Codable { let title: String; let target: String }
var rows = [TOCRow]()
for index in 3...7 {
    guard let page = pdf.page(at:index) else { fatalError("Missing TOC page") }
    for j in 0..<31 {
        let y = 595.28 - 46 - 37 - CGFloat(j)*15
        let title = page.selection(for: CGRect(x: 44, y: y-4, width: 300, height: 13))?.string ?? ""
        let target = page.selection(for: CGRect(x: 351, y: y-4, width: 32, height: 13))?.string ?? ""
        if !title.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty {
            rows.append(TOCRow(title:title,target:target))
        }
    }
}
try JSONEncoder().encode(rows).write(to:dir.appendingPathComponent("pdf-toc.json"))
try JSONEncoder().encode(result).write(to:dir.appendingPathComponent("pdf-pages.json"))
print("Extracted \(result.count) pages")
