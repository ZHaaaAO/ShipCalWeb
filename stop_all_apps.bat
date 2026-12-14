@echo off
chcp 65001 >nul
title 停止所有船舶结构计算服务
echo 正在停止 8010 ~ 8019 端口上的计算服务进程...

for %%P in (8010 8011 8012 8013 8014 8015 8016 8017 8018 8019) do (
    for /f "tokens=5" %%a in ('netstat -aon ^| findstr :%%P') do (
        echo 正在终止端口 %%P 上的进程 PID: %%a
        taskkill /F /PID %%a >nul 2>&1
    )
)

echo 全部服务已停止！
pause
