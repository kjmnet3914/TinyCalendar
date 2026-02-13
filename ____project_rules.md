# TinyCalendar 프로젝트 규칙

## 핵심 원칙
- 모든 UI 텍스트, 주석, 가이드는 **한글**로 작성
- Python 3.10+ / PySide6 기반 윈도우 데스크톱 앱
- MVC 패턴 준수 (models / views / controllers 분리)

## 코드 스타일
- UTF-8 인코딩 필수
- 타입 힌트 적극 사용
- docstring: 한글로 작성

## 터미널
- PowerShell 사용
- `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8` 선행

## Git
- 커밋 메시지: 한글 허용
- data/ 폴더(DB 파일)는 .gitignore에 포함
