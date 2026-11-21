"""Optional Windows/Word export using late binding; install pywin32 if needed."""
import argparse
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=root / 'output/report/小组分工明细表_三人均分_可填写.docx')
    parser.add_argument('--output', type=Path, default=root / 'output/report/小组分工明细表_三人均分_待填写.pdf')
    args = parser.parse_args()
    try:
        import pythoncom
        import win32com.client.dynamic
    except ImportError:
        parser.error('Install pywin32 on Windows, or open the DOCX in Word and export to PDF manually.')
    pythoncom.CoInitialize()
    word = document = None
    try:
        word = win32com.client.dynamic.Dispatch('Word.Application')
        word.Visible = False
        word.DisplayAlerts = 0
        document = word.Documents.Open(str(args.input.resolve()), False, True, False)
        document.ExportAsFixedFormat(str(args.output.resolve()), 17)
        print(f'Exported {args.output}')
    finally:
        try:
            if document is not None:
                document.Close(False)
        finally:
            if word is not None:
                word.Quit()
            pythoncom.CoUninitialize()


if __name__ == '__main__':
    main()
