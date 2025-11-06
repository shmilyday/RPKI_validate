import requests
import json
import sys
import os
import re
from datetime import datetime


def validate_prefix_asn(asn, prefix):
    """通过 Routinator API 验证前缀+ASN的有效性"""
    url = f"http://127.0.0.1:8323/api/v1/validity/{asn}/{prefix}"
    try:
        response = requests.get(url)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"请求错误: {e}")
        return None

def extract_validation_result(data):
    """从JSON响应中提取验证结果"""
    if not data:
        return "error"
    
    try:
        # 从嵌套结构中提取状态
        state = data["validated_route"]["validity"]["state"]
    
        return state
    except KeyError:
        return "unknown"

def process_input_file(input_file, output_file):
    """处理输入文件并生成验证结果"""
    # 检查输入文件是否存在
    if not os.path.exists(input_file):
        print(f"错误: 输入文件 {input_file} 不存在")
        return
    
    # 统计信息
    processed = 0
    valid_count = 0
    invalid_count = 0
    not_found_count = 0
    error_count = 0
    
     #进度显示
    try:
        file_size = os.path.getsize(input_file)
    except:
        file_size = 0
    processed_bytes = 0
    last_report = 0
    
    
    
    with open(input_file, 'r') as infile, open(output_file, 'w') as outfile:
    
        
        for line in infile:
            # 跳过空行和注释
            if not line.strip() or line.startswith('#'):
                continue
                
            # 提取前缀和AS号（支持多种格式）
            parts = line.strip().split(' ')
          
                
            prefix = parts[0]
            asn = parts[1]
            
            # 标准化AS号格式（添加AS前缀）
            
            
            # 调用API验证
            result = validate_prefix_asn(asn, prefix)
            status = extract_validation_result(result)
            
            # 获取时间戳
            timestamp = result.get('generatedTime', 'N/A') if result else 'N/A'
            
            # 写入结果
            result_line = f"{prefix:<16} {asn:<8} {status:<10}\n"
            outfile.write(result_line)
            
            # 更新统计
            processed += 1
            if status == "valid":
                valid_count += 1
            elif status == "invalid":
                invalid_count += 1
            elif status == "not-found":
                not_found_count += 1
            else:
                error_count += 1
            
            # 每处理10条显示进度

            if processed % 1000 == 0:
                print(f"已处理: {processed} 条记录...")
                      
            #统计
            processed_bytes += len(line)
                
            # 每处理10000行或每秒报告一次进度
            current_time = datetime.now().timestamp()
            if processed % 10000 == 0 or current_time - last_report > 1:
                if file_size > 0:
                    progress = min(100, processed_bytes / file_size * 100)
                    print(f"\r处理进度: {progress:.2f}% | 已处理: {processed} 条路由", end="")
                else:
                    print(f"\r已处理:{processed} 条路由", end="")
                last_report = current_time
                sys.stdout.flush()
    # 生成统计摘要
    summary = f"\n# 验证摘要\n"
    summary += f"# 总记录数: {processed}\n"
    summary += f"# 有效(valid): {valid_count}\n"
    summary += f"# 无效(invalid): {invalid_count}\n"
    summary += f"# 未找到(not-fount): {not_found_count}\n"
    summary += f"# 错误/未知(error/unknown): {error_count}\n"
    
    
        
    
    print(summary)

if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("使用方法: python3 routinator_validator.py 输入文件.txt 输出文件.txt")
        print("输入文件格式示例: 100.15.0.0/16 701")
        sys.exit(1)
    
    input_file = sys.argv[1]
    output_file = sys.argv[2]
    
    # 检查Routinator服务是否可用
    try:
        test_response = requests.get("http://127.0.0.1:8323/metrics", timeout=5)
        if test_response.status_code != 200:
            print("警告: Routinator API 响应异常，请确保服务正在运行")
    except requests.exceptions.RequestException:
        print("错误: 无法连接到 Routinator API (http://127.0.0.1:8323)")
        print("请确保 Routinator 服务已启动并正确配置")
        sys.exit(1)
    
    process_input_file(input_file, output_file)
