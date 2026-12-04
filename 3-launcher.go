package main

import (
	"archive/zip"
	"bytes"
	_ "embed"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"unicode/utf16"
	"unsafe"
)

//go:embed rt.zip
var rtZip []byte

const version = "1"

var (
	user32   = syscall.NewLazyDLL("user32.dll")
	comdlg32 = syscall.NewLazyDLL("comdlg32.dll")
	msgBox   = user32.NewProc("MessageBoxW")
	getOpen  = comdlg32.NewProc("GetOpenFileNameW")
)

func u16(s string) *uint16 { p, _ := syscall.UTF16PtrFromString(s); return p }

func box(title, text string) {
	// MB_OK | MB_ICONINFORMATION | MB_SETFOREGROUND | RTL reading + right align
	msgBox.Call(0, uintptr(unsafe.Pointer(u16(text))), uintptr(unsafe.Pointer(u16(title))), 0x40|0x10000|0x100000|0x80000)
}

type ofn struct {
	lStructSize       uint32
	hwndOwner         uintptr
	hInstance         uintptr
	lpstrFilter       *uint16
	lpstrCustomFilter *uint16
	nMaxCustFilter    uint32
	nFilterIndex      uint32
	lpstrFile         *uint16
	nMaxFile          uint32
	lpstrFileTitle    *uint16
	nMaxFileTitle     uint32
	lpstrInitialDir   *uint16
	lpstrTitle        *uint16
	Flags             uint32
	nFileOffset       uint16
	nFileExtension    uint16
	lpstrDefExt       *uint16
	lCustData         uintptr
	lpfnHook          uintptr
	lpTemplateName    *uint16
	pvReserved        uintptr
	dwReserved        uint32
	FlagsEx           uint32
}

func pick() []string {
	buf := make([]uint16, 65536)
	filter := utf16.Encode([]rune("PDF\x00*.pdf\x00\x00"))
	var o ofn
	o.lStructSize = uint32(unsafe.Sizeof(o))
	o.lpstrFilter = &filter[0]
	o.nFilterIndex = 1
	o.lpstrFile = &buf[0]
	o.nMaxFile = uint32(len(buf))
	o.lpstrTitle = u16("اختر ملفات PDF للتحويل إلى Word")
	// OFN_ALLOWMULTISELECT 0x200 | OFN_EXPLORER 0x80000 | FILEMUSTEXIST 0x1000 | PATHMUSTEXIST 0x800
	o.Flags = 0x200 | 0x80000 | 0x1000 | 0x800
	r, _, _ := getOpen.Call(uintptr(unsafe.Pointer(&o)))
	if r == 0 {
		return nil
	}
	var parts []string
	start := 0
	for i := 0; i < len(buf); i++ {
		if buf[i] == 0 {
			if i == start {
				break
			}
			parts = append(parts, string(utf16.Decode(buf[start:i])))
			start = i + 1
		}
	}
	if len(parts) == 1 {
		return parts
	}
	var out []string
	for _, f := range parts[1:] {
		out = append(out, filepath.Join(parts[0], f))
	}
	return out
}

func extract(dst string) error {
	zr, err := zip.NewReader(bytes.NewReader(rtZip), int64(len(rtZip)))
	if err != nil {
		return err
	}
	for _, f := range zr.File {
		p := filepath.Join(dst, filepath.FromSlash(f.Name))
		if f.FileInfo().IsDir() {
			os.MkdirAll(p, 0o755)
			continue
		}
		os.MkdirAll(filepath.Dir(p), 0o755)
		rc, err := f.Open()
		if err != nil {
			return err
		}
		w, err := os.Create(p)
		if err != nil {
			rc.Close()
			return err
		}
		_, err = io.Copy(w, rc)
		w.Close()
		rc.Close()
		if err != nil {
			return err
		}
	}
	return os.WriteFile(filepath.Join(dst, ".ok"), []byte(version), 0o644)
}

func main() {
	files := os.Args[1:]
	if len(files) == 0 {
		files = pick()
	}
	if len(files) == 0 {
		return
	}
	base := os.Getenv("LOCALAPPDATA")
	if base == "" {
		base = os.TempDir()
	}
	rt := filepath.Join(base, "PDF2WordAR", "rt"+version)
	if _, err := os.Stat(filepath.Join(rt, ".ok")); err != nil {
		os.RemoveAll(rt)
		if err := extract(rt); err != nil {
			box("PDF → Word", "فشل تجهيز البرنامج: "+err.Error())
			return
		}
	}
	args := append([]string{filepath.Join(rt, "convert.py")}, files...)
	cmd := exec.Command(filepath.Join(rt, "python.exe"), args...)
	cmd.Dir = rt
	cmd.Env = append(os.Environ(), "PYTHONUTF8=1", "PYTHONIOENCODING=utf-8", "PYTHONDONTWRITEBYTECODE=1")
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000}
	out, err := cmd.CombinedOutput()
	var ok, bad []string
	for _, l := range strings.Split(string(out), "\n") {
		l = strings.TrimSpace(l)
		if strings.HasPrefix(l, "OK|") {
			ok = append(ok, strings.TrimPrefix(l, "OK|"))
		} else if strings.HasPrefix(l, "ERR|") {
			bad = append(bad, strings.TrimPrefix(l, "ERR|"))
		}
	}
	msg := ""
	if len(ok) > 0 {
		msg += "تم تحويل " + itoa(len(ok)) + " ملف. الملفات بجوار ملفات الـ PDF:\n" + strings.Join(ok, "\n")
	}
	if len(bad) > 0 {
		msg += "\n\nفشل:\n" + strings.Join(bad, "\n")
	}
	if msg == "" {
		msg = "لم يتم التحويل."
		if err != nil {
			msg += "\n" + err.Error()
		}
		msg += "\n" + string(out)
	}
	box("PDF → Word", msg)
}

func itoa(n int) string {
	if n == 0 {
		return "0"
	}
	s := ""
	for n > 0 {
		s = string(rune('0'+n%10)) + s
		n /= 10
	}
	return s
}
