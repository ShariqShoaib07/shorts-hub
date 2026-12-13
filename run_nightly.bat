@echo off
rem Runs from the folder this file is in, so it works wherever the project lives.
cd /d "%~dp0"
if exist venv\Scripts\activate.bat call venv\Scripts\activate.bat
if not exist output mkdir output
python ingest_all.py >> output\nightly_log.txt 2>&1
python make_review_pack.py >> output\nightly_log.txt 2>&1
python make_all.py >> output\nightly_log.txt 2>&1
python export_posts.py >> output\nightly_log.txt 2>&1
