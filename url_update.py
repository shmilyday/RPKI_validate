import re
import os
from datetime import datetime

def update_url_dates(input_file, output_file, new_date_str):
    """
    根据新的日期更新URL中的日期部分
    
    参数:
    input_file: 包含原始URL的输入文件
    output_file: 更新后的URL输出文件
    new_date_str: 用户输入的新日期字符串，格式为YYYY.MM.DD
    """
    try:
        # 解析用户输入的日期
        new_date = datetime.strptime(new_date_str, "%Y.%m.%d")
        
        # 生成新日期格式
        path_date = new_date.strftime("%Y.%m")  # 用于路径的日期格式: YYYY.MM
        file_date = new_date.strftime("%Y%m%d")  # 用于文件名的日期格式: YYYYMMDD
        
        # 读取原始文件
        with open(input_file, 'r') as f:
            content = f.read()
        
        # 使用正则表达式替换日期
        # 替换路径中的日期 (YYYY.MM)
        updated_content = re.sub(
            r'/bgpdata/\d{4}\.\d{2}/', 
            f'/bgpdata/{path_date}/', 
            content
        )
        
        # 替换文件名中的日期 (YYYYMMDD)
        updated_content = re.sub(
            r'rib\.\d{8}\.', 
            f'rib.{file_date}.', 
            updated_content
        )
        
        # 写入更新后的内容到输出文件
        with open(output_file, 'w') as f:
            f.write(updated_content)
            
        print(f"成功更新日期! 新日期: {new_date_str}")
        print(f"输出文件: {output_file}")
        
    except ValueError:
        print("日期格式错误! 请使用YYYY.MM.DD格式 (例如: 2025.08.26)")
    except FileNotFoundError:
        print(f"输入文件未找到: {input_file}")
    except Exception as e:
        print(f"发生错误: {str(e)}")

def main():
    # 输入和输出文件名
    input_file = "database.txt"  # 包含原始URL的文件
    output_file = "updated_urls.txt"  # 更新后的URL输出文件
    
    # 获取用户输入的日期
    new_date = input("请输入新日期 (格式: YYYY.MM.DD): ")
    
    # 更新URL日期
    update_url_dates(input_file, output_file, new_date)

if __name__ == "__main__":
    main()
