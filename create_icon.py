"""
Create a custom icon for AudioTools application.
Generates a PNG icon with audio waveform theme.
"""
from PIL import Image, ImageDraw
import math

# Create a 256x256 image with transparent background
size = 256
img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
draw = ImageDraw.Draw(img)

# Dark background circle
center = size // 2
radius = 120
draw.ellipse([center-radius, center-radius, center+radius, center+radius],
             fill=(30, 30, 40, 255), outline=(70, 140, 255, 255), width=4)

# Draw audio waveform pattern
wave_color = (70, 140, 255, 255)  # Blue
accent_color = (144, 238, 144, 255)  # Light green

# Draw stylized waveform bars
num_bars = 7
bar_width = 14
spacing = 8
total_width = (num_bars * bar_width) + ((num_bars - 1) * spacing)
start_x = (size - total_width) // 2

# Heights for each bar (creates waveform effect)
heights = [30, 60, 80, 90, 70, 50, 35]

for i, height in enumerate(heights):
    x = start_x + (i * (bar_width + spacing))
    bar_height = height
    y_top = center - (bar_height // 2)
    y_bottom = center + (bar_height // 2)

    # Alternate colors for visual interest
    color = wave_color if i % 2 == 0 else accent_color

    # Draw rounded rectangle (bar)
    draw.rounded_rectangle(
        [x, y_top, x + bar_width, y_bottom],
        radius=4,
        fill=color
    )

# Add small circle accent in top right (like a notification dot)
accent_x = center + 85
accent_y = center - 85
draw.ellipse([accent_x-8, accent_y-8, accent_x+8, accent_y+8],
             fill=accent_color)

# Save as PNG
img.save('C:\\scripts\\AudioTools\\audiotools_icon.png', 'PNG')
print("Icon created: audiotools_icon.png")

# Also create ICO format for Windows
img_ico = img.resize((64, 64), Image.Resampling.LANCZOS)
img_ico.save('C:\\scripts\\AudioTools\\audiotools_icon.ico', format='ICO', sizes=[(64, 64)])
print("Icon created: audiotools_icon.ico")
