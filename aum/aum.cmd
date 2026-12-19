@echo off
rem aum on native Windows: runs aum.py next to this file.
rem Data: AUM_ROOT if set, else aum-data next to this file (aum.py finds it).
python -B "%~dp0aum.py" %*
