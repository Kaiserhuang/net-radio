"""
Station list parser - reads stations from XLS file
"""
import os
from dataclasses import dataclass, field


@dataclass
class Station:
    name: str
    url: str
    category: str = ""
    region: str = ""


def infer_category(name: str, region: str) -> str:
    """Infer a broad category from station name and region."""
    n = name.lower() + region.lower()
    if any(k in n for k in ["cri", "hitfm", "cgtn", "国际"]):
        return "国际台"
    if any(k in n for k in ["中央", "cnr", "中国之声", "经济之声", "音乐之声", "中华之声", "神州之声", "华夏之声", "香港之声", "中国交通广播", "中国乡村之声"]):
        return "中央台"
    if any(k in n for k in ["音乐", "music"]):
        return "音乐台"
    if any(k in n for k in ["交通", "路况"]):
        return "交通台"
    if any(k in n for k in ["新闻", "资讯", "news"]):
        return "新闻台"
    if region:
        r = region
        for area, keywords in [
            ("北京", ["北京"]),
            ("上海", ["上海"]),
            ("天津", ["天津"]),
            ("广东", ["广东", "广州", "深圳", "珠海", "佛山", "东莞", "中山"]),
            ("浙江", ["浙江", "杭州", "宁波", "温州"]),
            ("江苏", ["江苏", "南京", "苏州", "无锡"]),
        ]:
            if any(k in r for k in keywords):
                return area
    return "其他"


def parse_stations(xls_path: str) -> list[Station]:
    """Parse the radio XLS file and return a list of Station objects."""
    if not os.path.exists(xls_path):
        print(f"XLS not found: {xls_path}")
        return []

    stations = []
    try:
        import xlrd
        wb = xlrd.open_workbook(xls_path)
        sheet = wb.sheet_by_index(0)

        current_region = ""

        for row in range(1, sheet.nrows):
            region = sheet.cell(row, 0).value.strip()
            name = sheet.cell(row, 1).value.strip()
            url_cell = sheet.cell(row, 2).value.strip()

            if region:
                current_region = region

            if not name or not url_cell:
                continue

            # URL is stored as "name,url" format, or just "url"
            parts = url_cell.split(",")
            if len(parts) >= 2 and (parts[-1].startswith("http://") or parts[-1].startswith("https://") or parts[-1].startswith("mms://")):
                url = parts[-1]
            else:
                url = url_cell

            if not name.startswith("http"):
                cat = infer_category(name, current_region)
                stations.append(Station(
                    name=name,
                    url=url,
                    category=cat,
                    region=current_region,
                ))

    except Exception as e:
        print(f"Error parsing XLS: {e}")

    return stations
