# RPKI BGP前缀验证工具集

## 项目概述
这是一个用于RPKI（资源公钥基础设施）BGP前缀起源验证的工具集，包含多个脚本用于下载、处理和验证BGP路由信息。

## 依赖要求

### 系统命令行工具
- **bash**: Shell环境
- **wget**: 用于下载BGP数据文件
- **bunzip2**: 用于解压.bz2文件
- **bgpdump**: 用于解析BGP RIB文件，提取前缀-AS对
- **awk**: 用于文本处理
- **sort/uniq**: 用于数据去重

### Python依赖
- Python 3.x
- **radix**: 用于构建前缀树索引 (msk_bgp_validator.py需要)
- **requests**: 用于API调用 (validator_curl.py需要)
- **ipaddress**: Python标准库，用于IP地址处理
- **json**: Python标准库，用于JSON数据处理
- **datetime**: Python标准库，用于时间戳处理

### 可选依赖
- **Routinator**: RPKI验证器服务，用于validator_curl.py脚本
  - 需在本地运行，监听127.0.0.1:8323

## 安装依赖

### 安装Python库
```bash
pip install radix requests
```

### 安装系统工具
根据不同的操作系统，使用相应的包管理器安装：

**Ubuntu/Debian**:
```bash
sudo apt-get update
sudo apt-get install bgpdump wget bzip2
```

**CentOS/RHEL**:
```bash
sudo yum install wget bzip2
# bgpdump可能需要从源码编译安装
```

## 工具说明

### 1. process_ribs.sh
下载并处理RouteViews BGP数据库，提取全球前缀-AS起源对。
使用方法：`./process_ribs.sh database.txt`

### 2. msk_bgp_validator.py
使用本地VRP（验证路由策略）数据文件验证BGP前缀起源。
使用方法：`python msk_bgp_validator.py <vrp_json_file> <simplified_bgp_file> <output_csv_file>`

### 3. validator_curl.py
通过Routinator API验证BGP前缀起源。
使用方法：`python3 validator_curl.py 输入文件.txt 输出文件.txt`

### 4. url_update.py
更新BGP数据URL中的日期信息。
使用方法：直接运行，根据提示输入新日期

## 文件说明
- **updated_urls.txt**: 包含更新日期后的BGP数据URL列表
- **database.txt**: 原始BGP数据URL列表（url_update.py使用）