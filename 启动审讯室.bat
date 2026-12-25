@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ==========================================
echo   🕵️  正在启动 AI 审讯室本地服务...
echo   👉  启动后请在浏览器打开: http://127.0.0.1:8788
echo   关闭本窗口或按 Ctrl+C 即可停止服务
echo ==========================================
python server.py
pause
