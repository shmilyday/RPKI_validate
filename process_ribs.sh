#!/bin/bash
# 文件名：process_bgp_database.sh
# 描述：处理RouteViews BGP数据库，提取全球前缀-AS起源对
# 用法：./process_bgp_database.sh database.txt

# 检查输入参数
if [ $# -ne 1 ]; then
    echo "用法: $0 <database.txt>"
    exit 1
fi

database_file="$1"
output_file="global_bgp_prefix_as.txt"
temp_combined="combined_prefix_as.tmp"

# 创建临时工作目录
work_dir="bgp_workdir"
mkdir -p "$work_dir"
cd "$work_dir" || exit

# 清空旧临时文件
> "$temp_combined"

echo "开始处理BGP数据库..."
total_files=$(wc -l < "../$database_file")
current=0

while IFS= read -r url; do
    ((current++))
    echo -e "\n处理文件 [$current/$total_files]: $url"
    
    # 1. 下载文件
    bz2_file=$(basename "$url")
    echo "下载中..."
    wget -q --show-progress "$url" -O "$bz2_file"
    
    # 2. 解压文件
    echo "解压中..."
    bunzip2 -k -f "$bz2_file" 2>/dev/null
    rib_file="${bz2_file%.*}"  # 移除.bz2扩展名
    
    # 3. 检查解压是否成功
    if [ ! -f "$rib_file" ]; then
        echo "警告: 解压失败 - $url"
        continue
    fi
    
    # 4. 使用bgpdump提取前缀-AS对
    echo "提取BGP数据..."
    temp_output="temp_${rib_file}.txt"
    
    bgpdump -m "$rib_file" | awk -F '|' '
    {
        prefix = $6
        as_path = $7
        communities = $11
        
        # 跳过无效行
        if (prefix == "") next
        origin_as = "UNKNOWN"
        
        # 从聚合器属性获取起源AS
        if (communities ~ /[0-9]+:[0-9]+/) {
            split(communities, agg, " ")
            for (i in agg) {
                if (agg[i] ~ /^[0-9]+:[0-9]+$/) {
                    split(agg[i], parts, ":")
                    origin_as = parts[2]
                    break
                }
            }
        }
        
        # 从AS_PATH获取最后一个AS
        if (origin_as == "UNKNOWN") {
            n = split(as_path, segments, " ")
            if (n > 0) {
                last_seg = segments[n]
                gsub(/[{}]/, "", last_seg)
                if (last_seg ~ /^[0-9]+$/) {
                    origin_as = last_seg
                }
            }
        }
        
        print prefix " " origin_as
    }' | sort | uniq > "$temp_output"
    
    # 5. 合并结果
    echo "合并结果..."
    cat "$temp_output" >> "$temp_combined"
    
    # 6. 清理临时文件
    rm -f "$bz2_file" "$rib_file" "$temp_output"
    
done < "../$database_file"

# 7. 全局去重
echo -e "\n正在进行全局去重..."
sort "$temp_combined" | uniq > "$output_file"

# 8. 移动最终结果并清理
mv "$output_file" ..
cd ..
rm -rf "$work_dir"

# 结果统计
total_entries=$(wc -l < "$output_file")
echo -e "\n处理完成! 共发现 ${total_entries} 条唯一前缀-AS对"
echo "结果保存在: $(pwd)/$output_file"
