@echo off
rem Build cakv_host.exe with MSVC, strict IEEE float32 semantics (no contraction / reassociation).
call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat" >nul
cd /d %~dp0
cl /nologo /O2 /fp:strict /W3 /Fe:cakv_host.exe cakv_host.c ..\..\..\OpenQUASAR\firmware\src\gemm\cakv_core.c
