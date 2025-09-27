"""3D Arc Scanner - Data Acquisition and Visualization Script
This script serves as the host-side controller for the 3D arc scanner.
It handles serial communication, data logging, and 3D model reconstruction.
"""
import serial
import csv
import time
import tkinter as tk
from tkinter import filedialog
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation, FFMpegWriter

# --- Script Configuration ---
# these constants define the script's operational parameters.
# BAUD_RATE must exactly match the value in the Arduino sketch to ensure
# proper communication. ARC_RADIUS_CM is a critical physical measurement
# from the central pan axis to the sensor's lens; it is fundamental to the
# coordinate transformation calculation that converts sensor readings into a 3D model.
SERIAL_PORT = 'COM5'
BAUD_RATE = 9600
OUTPUT_CSV_FILE = 'scan_data_triangle_1line.csv' # construct new name per scan
ARC_RADIUS_CM = 10


def capture_scan_data():
    """Establishes a serial connection to capture and log scan data.

    This function orchestrates the data capture process. It implements a
    handshake protocol by first sending a start byte ('S') to the waiting
    Arduino to initiate the scan. This synchronization is crucial to prevent
    data loss during connection setup. The function then enters a loop,
    reading all incoming serial data, decoding it from UTF-8 bytes, and
    writing it to a CSV file until a "SCAN_COMPLETE" termination signal
    is received from the Arduino. The `try...except` block provides
    robust error handling for connection failures or user interruption.
    """
    print(f"Attempting to connect to {SERIAL_PORT} at {BAUD_RATE} baud...")
    try:
        # the 'with' statement ensures the serial port is properly closed even if errors occur
        with serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=2) as ser:
            time.sleep(2) # wait for the connection to stabilize

            # initiate the handshake to start the scan on the arduino
            ser.write(b'S')
            print("Start command 'S' sent to Arduino.")
            ser.flushInput() # clear any old data in the input buffer
            print(f"Connection successful. Saving data to {OUTPUT_CSV_FILE}")

            with open(OUTPUT_CSV_FILE, 'w', newline='') as csvfile:
                csv_writer = csv.writer(csvfile)

                # the first line from the arduino is expected to be the csv header
                header = ser.readline().decode('utf-8').strip().split(',')
                if header:
                    csv_writer.writerow(header)
                    print(f"Header received: {header}")

                # loop to receive and log data points
                print("Receiving data... Press Ctrl+C to stop early.")
                while True:
                    line = ser.readline().decode('utf-8').strip()
                    if line:
                        if line == "SCAN_COMPLETE":
                            print("\nScan complete message received from Arduino.")
                            break # exit the loop
                        # write the raw comma-separated line to the file
                        csv_writer.writerow(line.split(','))

    except serial.SerialException as e:
        print(f"Error: Could not connect to the serial port. {e}")
    except KeyboardInterrupt:
        print("\nData capture stopped by user.")
    except Exception as e:
        print(f"An unexpected error occurred: {e}")


def select_csv_file():
    """Opens a native OS file dialog to select a CSV file.

    This function abstracts the file selection process using the tkinter
    GUI toolkit. By instantiating and immediately withdrawing a root Tk
    window (`root.withdraw()`), we can leverage the library's native OS
    file dialog without rendering a full GUI application. This provides a
    user-friendly file selection experience.

    Returns:
        str: The absolute path to the selected file, or an empty string if cancelled.
    """
    root = tk.Tk()
    root.withdraw() # hide the main tkinter window
    file_path = filedialog.askopenfilename(
        title="Select a CSV Scan File",
        filetypes=[("CSV Files", "*.csv"), ("All Files", "*.*")]
    )
    return file_path


def reconstruct_and_plot(csv_filepath):
    """Loads, processes, and visualizes scan data as a 3D point cloud.

    This function contains the core mathematical logic for 3D reconstruction.
    It first loads the raw data from the CSV using numpy's efficient
    `loadtxt` function. It then performs a spherical to Cartesian coordinate
    transformation. The geometry is modeled as a spherical system where the
    pan angle is the azimuth, the arc angle is the elevation, and the
    object radius is the radial distance. This object radius is calculated
    by subtracting the sensor's measurement from the known physical arm
    length of the scanner. The final (X, Y, Z) coordinates are then
    visualized using a 3D scatter plot and an animated video is generated.

    Args:
        csv_filepath (str): The path to the CSV file containing the scan data.
    """
    print(f"Reading data from {csv_filepath}...")
    try:
        # load the raw data, skipping the header. data is in [pan, arc, distance] columns
        data = np.loadtxt(csv_filepath, delimiter=',', skiprows=2)
        pan_angle_deg = data[:, 0]
        arc_angle_deg = data[:, 1]
        distance_cm = data[:, 2]


        # --- coordinate transformation ---
        # convert degrees to radians for numpy's trig functions
        pan_angle_rad = np.deg2rad(pan_angle_deg)
        arc_angle_rad = np.deg2rad(arc_angle_deg)

        # calculate the true radius from the center to the object's surface
        object_radius = ARC_RADIUS_CM - distance_cm
        
        # apply the standard spherical to cartesian equations
        x = object_radius * np.cos(arc_angle_rad) * np.cos(pan_angle_rad)
        z = object_radius * np.cos(arc_angle_rad) * np.sin(pan_angle_rad)
        y = object_radius * np.sin(arc_angle_rad)

        # --- 3d visualization ---
        print("Generating 3D scatter plot...")
        fig = plt.figure(figsize=(12, 9))
        ax = fig.add_subplot(111, projection='3d')
        
        # use the y-value (height) to color the points, creating a heatmap effect
        sc = ax.scatter(x, z, y, c=y, cmap='jet')
        
        # formatting the plot for clarity
        ax.set_title("3D Point Cloud Reconstruction", fontsize=16)
        ax.set_xlabel("X-axis (in)", fontsize=12)
        ax.set_ylabel("Z-axis (in)", fontsize=12)
        ax.set_zlabel("Y-axis (in)", fontsize=12)
        ax.set_aspect('auto')
        ax.set_facecolor('#e0e0e0')
        fig.set_facecolor('#e0e0e0')

        # set a static view for the initial plot and saved image
        elev_ang = 40
        azim_ang = -110
        roll_ang = 0
        ax.view_init(elev=elev_ang, azim=azim_ang, roll=roll_ang)
        plt.tight_layout()

        # save a static png of the initial view
        filename = f"60_view_elev_{elev_ang}_azim_{azim_ang}_roll_{roll_ang}.png"
        plt.savefig(filename)
        plt.show() # display the interactive plot

        # --- animation generation ---
        base_elevation = 5
        elevation_swing = 20
        num_bob_cycles = 1

        def update_camera(frame):
            # this function gets called for each frame of the video to update the camera angle
            elevation_angle_video = base_elevation + elevation_swing * np.sin(np.radians(frame * num_bob_cycles))
            ax.view_init(elev=elevation_angle_video, azim=frame * .5, roll=0)
            return fig,

        # configure the animation's length
        num_frames = 720
        animation = FuncAnimation(fig, update_camera, frames=num_frames, blit=False)

        # set up the high-quality video writer using ffmpeg
        output_filename = 'pyramid_rotation_360_sin2_60.mp4'
        writer = FFMpegWriter(fps=60, bitrate=8000)
        
        print(f"Saving animation to '{output_filename}'...")
        animation.save(output_filename, writer=writer)

    except FileNotFoundError:
        print(f"Error: The file '{csv_filepath}' was not found.")
    except Exception as e:
        print(f"An error occurred during reconstruction: {e}")


def main():
    """Provides a command-line interface to run the script's functions.

    This function serves as the main entry point for the user. It creates
    a simple command-line interface (cli) in a `while True` loop,
    presenting the user with operational choices and calling the
    appropriate function based on their input.
    """
    while True:
        choice = input(
            "\nSelect an option:\n"
            "1. Capture new scan data from Arduino\n"
            "2. Reconstruct 3D model from a file\n"
            "3. Exit\n"
            "Enter your choice (1, 2, or 3): "
        )
        if choice == '1':
            capture_scan_data()
        elif choice == '2':
            selected_file = select_csv_file()
            if selected_file:
                reconstruct_and_plot(selected_file)
            else:
                print("File selection cancelled.")
        elif choice == '3':
            print("Exiting.")
            break
        else:
            print("Invalid choice. Please enter 1, 2, or 3.")

# the `if __name__ == "__main__":` construct is a standard python idiom.
# it ensures that the `main()` function is executed only when this script is run
# directly by the python interpreter, not when it is imported as a module
# into another script. this allows the code to be both runnable and reusable.
if __name__ == "__main__":
    main()

