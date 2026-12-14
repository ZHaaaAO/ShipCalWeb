@echo off
chcp 65001 >nul
title 船舶结构计算微服务集群总控
echo 正在启动全量独立计算应用微服务集群...
python start_all_apps.py
pause
