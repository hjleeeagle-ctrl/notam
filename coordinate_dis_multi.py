import re
import webbrowser
import os
import folium
from flask import Flask, request, render_template_string


# -------------------------------------------------
# 좌표 변환 함수
# 형식:
# 363650N1255940E
# -------------------------------------------------
def parse_coord(coord):
    pattern = r"(\d{2})(\d{2})(\d{2})([NS])(\d{3})(\d{2})(\d{2})([EW])"
    match = re.match(pattern, coord.strip())

    if not match:
        raise ValueError(f"잘못된 좌표 형식: {coord}")

    lat_deg, lat_min, lat_sec, lat_dir, lon_deg, lon_min, lon_sec, lon_dir = match.groups()

    lat = (
        int(lat_deg)
        + int(lat_min) / 60
        + int(lat_sec) / 3600
    )

    lon = (
        int(lon_deg)
        + int(lon_min) / 60
        + int(lon_sec) / 3600
    )

    if lat_dir == "S":
        lat *= -1

    if lon_dir == "W":
        lon *= -1

    return [lat, lon]


# -------------------------------------------------
# 지도 생성 로직
# -------------------------------------------------
def generate_map(raw_text):

    if not raw_text.strip():
        raise ValueError("좌표를 입력하세요.")

    # 좌표 문자열 중간 줄바꿈 제거
    raw_text = re.sub(
        r"(\d{5,6})\s*\n\s*(\d[NS]\d{7}[EW])",
        r"\1\2",
        raw_text
    )

    raw_text = re.sub(
        r"([EW])-?\s*\n\s*(\d{6}[NS])",
        r"\1-\2",
        raw_text
    )

    # 여러 개 NOTAM 분리
    notam_pattern = r"(?=\d{2}[A-Z]{3}\d{2}\s+\d{2}:\d{2}\s*-\s*\d{2}[A-Z]{3}\d{2}\s+\d{2}:\d{2})"
    notam_blocks = re.split(notam_pattern, raw_text)

    notam_blocks = [block.strip() for block in notam_blocks if block.strip()]

    parsed_notams = []

    coord_pattern = r"\d{6}[NS]\d{7}[EW]"

    for block in notam_blocks:

        coord_list = re.findall(coord_pattern, block)

        if len(coord_list) >= 1:
            points = [parse_coord(c) for c in coord_list]

            radius_nm = None

            radius_match = re.search(
                r"RADIUS\s+(\d+(?:\.\d+)?)NM",
                block,
                re.IGNORECASE
            )

            if radius_match:
                radius_nm = float(radius_match.group(1))

            parsed_notams.append({
                "text": block.strip(),
                "coords": coord_list,
                "points": points,
                "radius_nm": radius_nm
            })

    if not parsed_notams:
        raise ValueError("좌표가 포함된 NOTAM이 없습니다.")

    all_points = []

    for item in parsed_notams:
        all_points.extend(item["points"])

    center_lat = sum(p[0] for p in all_points) / len(all_points)
    center_lon = sum(p[1] for p in all_points) / len(all_points)

    m = folium.Map(
        location=[center_lat, center_lon],
        zoom_start=8
    )

    for item in parsed_notams:

        popup_text = item["text"].replace("\n", "<br>")
        points = item["points"]
        coord_list = item["coords"]
        radius_nm = item.get("radius_nm")

        if len(points) == 1:

            if radius_nm is not None:
                radius_m = radius_nm * 1852
            else:
                radius_m = 3000

            folium.Circle(
                location=points[0],
                radius=radius_m,
                color="blue",
                weight=3,
                fill=True,
                fill_color="blue",
                fill_opacity=0.35,
                popup=folium.Popup(popup_text, max_width=500)
            ).add_to(m)

        elif len(points) >= 3:
            folium.Polygon(
                locations=points,
                color="blue",
                weight=3,
                fill=True,
                fill_color="blue",
                fill_opacity=0.35,
                popup=folium.Popup(popup_text, max_width=500)
            ).add_to(m)

        for idx, p in enumerate(points):
            folium.CircleMarker(
                location=p,
                radius=4,
                color="red",
                fill=True,
                fill_opacity=1,
                popup=folium.Popup(f"Point {idx + 1}<br>{coord_list[idx]}", max_width=300)
            ).add_to(m)

    return m._repr_html_()


# -------------------------------------------------
# Flask 웹앱
# -------------------------------------------------
app = Flask(__name__)

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="ko">
<head>
    <meta charset="UTF-8">
    <title>NOTAM Polygon Map Generator</title>

    <style>
        body {
            font-family: Arial, sans-serif;
            background: #f4f4f4;
            margin: 0;
            padding: 0;
        }

        .container {
            width: 95%;
            max-width: 1400px;
            margin: 20px auto;
        }

        h1 {
            text-align: center;
        }

        textarea {
            width: 100%;
            height: 220px;
            font-family: Consolas, monospace;
            font-size: 14px;
            padding: 10px;
            box-sizing: border-box;
            border-radius: 8px;
            border: 1px solid #ccc;
        }

        .button-group {
            margin-top: 10px;
            margin-bottom: 20px;
        }

        button {
            background: #4CAF50;
            color: white;
            border: none;
            padding: 12px 20px;
            font-size: 15px;
            border-radius: 6px;
            cursor: pointer;
            margin-right: 10px;
        }

        button:hover {
            opacity: 0.9;
        }

        .map-container {
            background: white;
            border-radius: 10px;
            overflow: hidden;
            box-shadow: 0 2px 8px rgba(0,0,0,0.15);
        }

        .error {
            color: red;
            margin-top: 10px;
            margin-bottom: 10px;
            font-weight: bold;
        }
    </style>
</head>
<body>

<div class="container">

    <h1>NOTAM Polygon Map Generator</h1>

    <form method="POST">

        <textarea name="notam_text">{{ input_text }}</textarea>

        <div class="button-group">
            <button type="submit">지도 생성</button>
        </div>

    </form>

    {% if error %}
        <div class="error">{{ error }}</div>
    {% endif %}

    {% if map_html %}
        <div class="map-container">
            {{ map_html|safe }}
        </div>
    {% endif %}

</div>

</body>
</html>
"""


@app.route("/", methods=["GET", "POST"])
def index():

    example_text = (
        "363650N1255940E-"
        "363100N1255940E-"
        "363100N1261200E-"
        "363650N1261200E-"
        "363650N1255940E"
    )

    map_html = None
    error = None

    input_text = example_text

    if request.method == "POST":

        input_text = request.form.get("notam_text", "")

        try:
            map_html = generate_map(input_text)
        except Exception as e:
            error = str(e)

    return render_template_string(
        HTML_TEMPLATE,
        map_html=map_html,
        error=error,
        input_text=input_text
    )


if __name__ == "__main__":
    webbrowser.open("http://127.0.0.1:5000")
    app.run(debug=True)