@echo off
"%~dp0..\.venv\Lib\site-packages\ziglang\zig.exe" c++ -target x86_64-windows-gnu %*
