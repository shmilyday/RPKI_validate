import ipaddress
import json
import sys
import os
from datetime import datetime
import radix
from collections import defaultdict

class BGPPrefixValidator:
    def __init__(self, vrp_file):
        """初始化验证器并加载VRP数据"""
        self.vrps = self.load_vrps(vrp_file)
        print(f"已加载 {len(self.vrps)} 条有效 VRP 记录")
        
        # 构建前缀树加速查找
        self.rtree, self.vrp_store = self.build_prefix_tree()
        print("前缀树索引构建完成")
    
    def build_prefix_tree(self):
        """构建前缀树加速覆盖关系检查"""
        rtree = radix.Radix()
        vrp_store = defaultdict(list)  # 存储每个节点的VRP列表
        
        for vrp in self.vrps:
            # 获取VRP前缀的字符串表示
            prefix_str = str(vrp["prefix"])
            
            # 查找或创建节点
            node = rtree.add(prefix_str)
            
            # 使用节点作为键存储VRP列表
            vrp_store[node].append(vrp)
        
        return rtree, vrp_store
    
    def load_vrps(self, file_path):
        """加载并处理VRP JSON文件"""
        with open(file_path, 'r') as f:
            data = json.load(f)
        
        vrps = []
        for roa in data["roas"]:
            try:
                # 转换ASN格式：AS13335 -> 13335
                asn_str = roa["asn"]
                if asn_str.startswith("AS"):
                    asn = int(asn_str[2:])
                else:
                    asn = int(asn_str)
                
                # 创建IP网络对象
                prefix_net = ipaddress.ip_network(roa["prefix"])
                
                # 添加到VRP列表
                vrps.append({
                    "asn": asn,
                    "prefix": prefix_net,
                    "max_length": roa["maxLength"],
                    "ta": roa.get("ta", "unknown")  # 处理可能缺少ta字段的情况
                })
            except (ValueError, ipaddress.AddressValueError) as e:
                print(f"警告: 跳过无效VRP条目 - {roa} | 错误: {e}")
        
        return vrps
    
    def parse_route_line(self, line):
        """解析简化格式的路由行: <prefix> <origin_as>"""
        parts = line.strip().split()
        if len(parts) < 2:
            return None
        
        try:
            prefix = parts[0]
            origin_as = int(parts[1])
            return {"prefix": prefix, "origin_as": origin_as}
        except ValueError:
            # 尝试处理可能有额外空格的情况
            try:
                prefix = " ".join(parts[:-1])
                origin_as = int(parts[-1])
                return {"prefix": prefix, "origin_as": origin_as}
            except:
                return None

    def validate_route(self, route_info):
        """根据RFC 6811验证路由前缀起源"""
        # RFC 特殊值定义
        ASN_NONE = -1  # 表示无效的AS_PATH
        AS0 = 0        # 保留的AS号
        
        try:
            # 创建IP网络对象 (strict=False允许非规范前缀)
            route_net = ipaddress.ip_network(route_info["prefix"], strict=False)
        except (ValueError, ipaddress.AddressValueError):
            return "Invalid (Invalid Prefix)"
        
        origin_as = route_info["origin_as"]
        
        # 处理特殊AS值 (RFC 6811 第4-5页)
        if origin_as == AS0:
            return "Invalid (AS0)"
        
        # 使用前缀树查找所有可能覆盖的VRP
        matched = False
        covered = False
        
        try:
            # 查找所有可能覆盖当前路由的VRP节点
            route_str = str(route_net)
            
            # 修复1: 使用search_covering而不是search_covered
            nodes = self.rtree.search_covering(route_str)
            
            # 修复2: 如果没有找到覆盖节点，尝试更宽的搜索
            if not nodes:
                # 尝试搜索更大的网络块
                for prefix_len in range(route_net.prefixlen - 1, 0, -1):
                    wider_net = route_net.supernet(new_prefix=prefix_len)
                    wider_str = str(wider_net)
                    nodes = self.rtree.search_covered(wider_str)
                    if nodes:
                        break
            
            for node in nodes:
                # 从存储中获取该节点的VRP列表
                vrp_list = self.vrp_store.get(node, [])
                
                # 遍历该节点的所有VRP
                for vrp in vrp_list:
                    # 检查IP版本是否匹配
                    if route_net.version != vrp["prefix"].version:
                        continue
                    
                    # 修复3: 显式检查覆盖关系
                    if not self.is_covered(route_net, vrp["prefix"]):
                        continue
                        
                    covered = True
                    
                    # 检查匹配条件 (Matched)
                    if (route_net.prefixlen <= vrp["max_length"] and 
                        origin_as != ASN_NONE and 
                        vrp["asn"] != AS0 and 
                        origin_as == vrp["asn"]):
                        matched = True
                        break  # 找到匹配，无需继续检查
                
                if matched:
                    break
        except Exception as e:
            print(f"验证异常: {route_info} | 错误: {str(e)}")
            return "Error"
        
        # 最终状态判断 (RFC 6811 第5页)
        if matched:
            return "Valid"
        elif covered:
            return "Invalid"
        else:
            return "NotFound"
    
    def is_covered(self, route_net, vrp_net):
        """检查路由前缀是否被VRP覆盖 (RFC 6811 第5页)"""
        # 检查网络地址是否匹配
        route_first_int = int(route_net.network_address)
        vrp_first_int = int(vrp_net.network_address)
        
        # 计算掩码
        mask = (1 << vrp_net.prefixlen) - 1 << (route_net.max_prefixlen - vrp_net.prefixlen)
        
        # 比较网络部分
        return (route_first_int & mask) == (vrp_first_int & mask)
    
    def process_simplified_file(self, bgp_file, output_file):
        """处理简化格式的BGP文件并输出验证结果"""
        stats = {
            "total": 0, 
            "valid": 0, 
            "invalid": 0, 
            "not_found": 0, 
            "errors": 0,
            "invalid_prefix": 0
        }
        
        # 获取文件大小用于进度显示
        try:
            file_size = os.path.getsize(bgp_file)
        except:
            file_size = 0
        processed_bytes = 0
        last_report = datetime.now().timestamp()
        line_count = 0
        
        with open(bgp_file, 'r') as infile, open(output_file, 'w') as outfile:
            # 写入CSV头部
            outfile.write("Prefix,OriginAS,ValidationStatus\n")
            
            for line in infile:
                stats["total"] += 1
                line_count += 1
                processed_bytes += len(line)
                
                # 每处理10000行或每秒报告一次进度
                current_time = datetime.now().timestamp()
                if line_count % 10000 == 0 or current_time - last_report > 1:
                    if file_size > 0:
                        progress = min(100, processed_bytes / file_size * 100)
                        print(f"\r处理进度: {progress:.2f}% | 已处理: {line_count} 条路由", end="")
                    else:
                        print(f"\r已处理: {line_count} 条路由", end="")
                    last_report = current_time
                    sys.stdout.flush()
                
                route_info = self.parse_route_line(line)
                
                if not route_info:
                    stats["errors"] += 1
                    continue
                
                # 验证路由
                try:
                    status = self.validate_route(route_info)
                except Exception as e:
                    print(f"\n验证错误: {line.strip()} | 错误: {str(e)}")
                    status = "Error"
                    stats["errors"] += 1
                
                # 调试特定前缀
                if route_info["prefix"] in ["100.42.193.0/24"]:
                    print(f"\n调试: {route_info['prefix']} - {status}")
                
                # 更新统计
                if status == "Valid":
                    stats["valid"] += 1
                elif status.startswith("Invalid"):
                    stats["invalid"] += 1
                    if "Invalid Prefix" in status:
                        stats["invalid_prefix"] += 1
                elif status == "NotFound":
                    stats["not_found"] += 1
                elif status == "Error":
                    stats["errors"] += 1
                
                # 写入结果
                outfile.write(
                    f"{route_info['prefix']},"
                    f"{route_info['origin_as']},"
                    f"{status}\n"
                )
        
        # 打印最终统计信息
        print("\n\n验证统计:")
        print(f"总路由数: {stats['total']}")
        if stats['total'] > 0:
            print(f"有效路由: {stats['valid']} ({stats['valid']/stats['total']:.2%})")
            print(f"无效路由: {stats['invalid']} ({stats['invalid']/stats['total']:.2%})")
            print(f"  其中无效前缀: {stats['invalid_prefix']}")
            print(f"未找到: {stats['not_found']} ({stats['not_found']/stats['total']:.2%})")
        print(f"错误/跳过: {stats['errors']}")
        print(f"结果已保存至: {output_file}")
        
        return stats

if __name__ == "__main__":
    if len(sys.argv) != 4:
        print("使用方法: python bgp_validator.py <vrp_json_file> <simplified_bgp_file> <output_csv_file>")
        print("简化文件格式: 每行包含 <prefix> <origin_as>")
        sys.exit(1)
    
    vrp_file = sys.argv[1]
    bgp_file = sys.argv[2]
    output_file = sys.argv[3]
    
    start_time = datetime.now()
    print(f"BGP 前缀起源验证开始于: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    
    try:
        validator = BGPPrefixValidator(vrp_file)
        stats = validator.process_simplified_file(bgp_file, output_file)
        
        # 保存统计摘要
        summary_file = os.path.splitext(output_file)[0] + "_summary.txt"
        with open(summary_file, 'w') as sf:
            sf.write(f"BGP Prefix Origin Validation Summary\n")
            sf.write(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            sf.write(f"VRP Source: {vrp_file}\n")
            sf.write(f"BGP Data: {bgp_file}\n")
            sf.write(f"Total Routes: {stats['total']}\n")
            if stats['total'] > 0:
                sf.write(f"Valid: {stats['valid']} ({stats['valid']/stats['total']:.2%})\n")
                sf.write(f"Invalid: {stats['invalid']} ({stats['invalid']/stats['total']:.2%})\n")
                sf.write(f"  - Invalid Prefixes: {stats['invalid_prefix']}\n")
                sf.write(f"NotFound: {stats['not_found']} ({stats['not_found']/stats['total']:.2%})\n")
            sf.write(f"Errors: {stats['errors']}\n")
        
        print(f"统计摘要已保存至: {summary_file}")
        
    except Exception as e:
        import traceback
        print(f"\n程序执行出错: {str(e)}")
        print("详细错误信息:")
        traceback.print_exc()
        sys.exit(2)
    
    end_time = datetime.now()
    duration = end_time - start_time
    print(f"验证完成于: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
    if 'stats' in locals() and stats['total'] > 0 and duration.total_seconds() > 0:
        print(f"总耗时: {duration.total_seconds():.2f} 秒")
        print(f"处理速度: {stats['total']/duration.total_seconds():.2f} 条/秒")
    else:
        print("验证未完成或未处理任何路由")
