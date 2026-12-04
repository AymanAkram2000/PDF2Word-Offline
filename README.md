# PDF2Word-Offline

محول PDF إلى Word يعمل 100% بدون إنترنت، مع دعم اللغة العربية.
PDF to Word converter that works 100% offline, with Arabic (RTL) support.

## الاستخدام / Usage
1. حمّل `PDF2Word-Offline.exe` من صفحة [Releases](../../releases/latest).
2. اضغط عليه مرتين: تفتح نافذة، اسحب ملفات PDF إليها أو اضغط "اختيار ملفات PDF".
3. تظهر ملفات Word في المجلد `Desktop\PDF2Word-Output` وفيها زر فتح الملف وفتح المجلد.

First run unpacks the engine to `%LOCALAPPDATA%\PDF2WordAR` (a few seconds).

## المتطلبات / Requirements
- Windows 10/11 64-bit (recommended). Windows 7 SP1 64-bit with update KB2999226 may work (untested).
- No internet, no installation, no Word needed.

## حدود / Limits
- PDFs made from Word/text work best. Scanned PDFs (images only) are not converted (no OCR).
- Complex layouts are approximate.

## Built with
Go launcher, Python 3.8, [pdf2docx](https://github.com/ArtifexSoftware/pdf2docx), PyMuPDF, OpenCV. Source of the launcher and the Arabic post-processing is in `launcher.go`, `server.py`, `ui.html`, `convert.py`, `arfix.py`.
Note: PyMuPDF is AGPL-licensed; this project is published as open source.
