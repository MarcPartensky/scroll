#!/usr/bin/env python3
import os
import glob
import shutil
import subprocess
import yaml
import sys
import math

# --- 1. Load Configuration ---
def load_config(config_path="config.yml"):
    if not os.path.exists(config_path):
        print(f"❌ Error: Configuration file '{config_path}' not found.")
        sys.exit(1)
    
    with open(config_path, 'r') as file:
        return yaml.safe_load(file)

# --- 2. System Checks ---
def check_dependencies():
    tools = ["ffmpeg", "convert", "mogrify", "pdftoppm"]
    missing = []
    for tool in tools:
        if not shutil.which(tool):
            missing.append(tool)
    
    if missing:
        print(f"❌ Error: Missing required tools: {', '.join(missing)}")
        print("   Please install them via NixOS (ffmpeg, imagemagick, poppler_utils).")
        sys.exit(1)

# --- 3. Helper to run shell commands ---
def run_command(command, description):
    print(f"   ... {description}")
    try:
        subprocess.run(command, check=True, shell=True, stderr=subprocess.PIPE)
    except subprocess.CalledProcessError as e:
        print(f"❌ Error during: {description}")
        print(f"   Command: {command}")
        print(f"   Error details: {e.stderr.decode().strip()}")
        sys.exit(1)

def main():
    print("🚀 Starting PDF to Scroll Video Converter...")
    
    # Load settings
    cfg = load_config()
    
    INPUT_DIR = cfg['input_folder']
    CACHE_DIR = cfg['cache_folder']
    OUTPUT_FILE = cfg['output_filename']
    WIDTH = cfg['resolution']['width']
    HEIGHT = cfg['resolution']['height']
    SEC_PER_SLIDE = cfg['timing']['seconds_per_slide']
    FPS = cfg['timing']['fps']

    check_dependencies()

    # Clean and create cache directory
    if os.path.exists(CACHE_DIR):
        shutil.rmtree(CACHE_DIR)
    os.makedirs(CACHE_DIR)

    # Find PDFs
    pdf_files = sorted(glob.glob(os.path.join(INPUT_DIR, "*.pdf")))
    if not pdf_files:
        print("❌ No PDF files found in the input folder.")
        sys.exit(1)

    print(f"📂 Found {len(pdf_files)} PDF(s). Processing...")

    # --- Step 1: Convert PDFs to Images ---
    global_counter = 1000 # Start at 1000 to keep sorting easy (1001, 1002...)
    
    for pdf in pdf_files:
        print(f"   📄 Processing: {os.path.basename(pdf)}")
        # Extract images using pdftoppm
        # We use a temp prefix, then rename them to ensure global order
        cmd = f"pdftoppm -png -r 150 \"{pdf}\" \"{CACHE_DIR}/temp\""
        run_command(cmd, "Extracting pages")

        # Rename extracted files to global sequence
        temp_files = sorted(glob.glob(os.path.join(CACHE_DIR, "temp-*.png")))
        for temp_img in temp_files:
            new_name = os.path.join(CACHE_DIR, f"slide_{global_counter}.png")
            os.rename(temp_img, new_name)
            global_counter += 1

    # --- Step 2: Resize Images ---
    print("📐 Resizing images to target width...")
    # Resize all images in cache to the target width (maintaining aspect ratio)
    cmd = f"mogrify -resize {WIDTH}x \"{CACHE_DIR}/*.png\""
    run_command(cmd, f"Resizing to width {WIDTH}px")

    # --- Step 3: Stitch Images Vertically ---
    print("puzzle Stitching images into one long strip...")
    big_image = os.path.join(CACHE_DIR, "combined_strip.png")
    # -append concatenates vertically
    cmd = f"convert \"{CACHE_DIR}/*.png\" -append \"{big_image}\""
    run_command(cmd, "Creating vertical strip")

    # --- Step 4: Calculate Duration ---
    total_slides = global_counter - 1000
    total_duration = total_slides * SEC_PER_SLIDE
    print(f"⏱️  Total Slides: {total_slides}")
    print(f"⏱️  Video Duration: {total_duration} seconds")

    # --- Step 5: Encode Video with Scroll Effect ---
    print("🎥 Encoding video (this might take time)...")
    
    # The math for the scroll: y = (image_height - video_height) * (current_time / total_duration)
    # This moves the crop window from top to bottom.
    
    ffmpeg_cmd = (
        f"ffmpeg -y -v error -stats "
        f"-loop 1 -i \"{big_image}\" "
        f"-vf \"crop={WIDTH}:{HEIGHT}:0:'(ih-oh)*t/{total_duration}',format=yuv420p\" "
        f"-t {total_duration} "
        f"-c:v libx264 -preset fast -crf 23 -r {FPS} "
        f"\"{OUTPUT_FILE}\""
    )
    
    # We use os.system or subprocess for this. Subprocess allows streaming stdout but requires complex handling.
    # os.system is fine here to see the ffmpeg progress bar.
    if os.system(ffmpeg_cmd) != 0:
        print("❌ Error during ffmpeg encoding.")
        sys.exit(1)

    print("\n------------------------------------------------")
    print(f"✅ SUCCESS! Video saved as: {OUTPUT_FILE}")
    print("------------------------------------------------")
    
    # Optional: cleanup
    # shutil.rmtree(CACHE_DIR) 

if __name__ == "__main__":
    main()
