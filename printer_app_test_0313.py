import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import serial
import time
import csv
import sv_ttk 
import webbrowser
import threading
from PIL import Image, ImageTk 

# --- THE LOGIC (Hardware Communication) ---
def send_valve_command(ser, cmd_str):
    """Sends the $ command to the STM32"""
    full_cmd = cmd_str + '\n'
    print(f"VALVE TX: {cmd_str}")
    if ser:
        ser.write(full_cmd.encode('utf-8'))
        try:
            ack = ser.read_until(b'\n').decode('utf-8').strip()
            print(f"VALVE RX: {ack}")
        except: pass

def send_motor_command(ser, cmd_str):
    """Sends the G-Code command to the motor motherboard"""
    full_cmd = cmd_str + '\n'
    print(f"MOTOR TX: {cmd_str}")
    if ser:
        ser.write(full_cmd.encode('utf-8'))
        # Usually standard motor boards reply with "ok" when they finish moving
        try:
            ack = ser.read_until(b'\n').decode('utf-8').strip()
            print(f"MOTOR RX: {ack}")
        except: pass

def test_inkjet_hardware():
    com_port = valve_com_combo.get()
    ch_num = channel_combo.get().split()[1] 
    pulse_val = pulse_entry.get() 
    command_string = f"${ch_num},PULSE,{pulse_val}"
    
    print(f"\n--- Testing Valve on {com_port} ---")
    try:
        printer_serial = serial.Serial(com_port, 115200, timeout=2)
        time.sleep(1)
        send_valve_command(printer_serial, command_string)
        printer_serial.close()
        sys_status_var.set("Hardware: CONNECTED")
        sys_status_label.config(foreground="#A8E6CF") 
        print("Test Complete.\n")
    except serial.SerialException:
        print(f"SIMULATION: Sending {command_string} to {com_port} (Hardware not plugged in)")

# --- THE LOGIC (Dynamic Grid & Excel Import) ---
drop_matrix = [] 

def generate_dynamic_grid():
    for widget in matrix_frame.winfo_children():
        widget.destroy()
    drop_matrix.clear()
    try:
        r_count = int(rows_entry.get())
        c_count = int(cols_entry.get())
    except ValueError:
        return
    for r in range(r_count):
        row_entries = []
        for c in range(c_count):
            box = ttk.Entry(matrix_frame, width=4, justify="center", font=("Segoe UI", 12))
            box.grid(row=r, column=c, padx=2, pady=2)
            box.insert(0, "0") 
            row_entries.append(box)
        drop_matrix.append(row_entries)

def import_from_excel():
    filepath = filedialog.askopenfilename(filetypes=[("CSV Files", "*.csv")])
    if not filepath: return 
    try:
        with open(filepath, newline='') as f:
            reader = csv.reader(f)
            data = list(reader)
        if not data: return
        rows_entry.delete(0, tk.END); rows_entry.insert(0, str(len(data)))
        cols_entry.delete(0, tk.END); cols_entry.insert(0, str(len(data[0])))
        generate_dynamic_grid()
        for r in range(len(data)):
            for c in range(len(data[r])):
                drop_matrix[r][c].delete(0, tk.END)
                drop_matrix[r][c].insert(0, str(data[r][c]).strip())
        print("Successfully loaded Excel data!")
    except Exception as e:
        messagebox.showerror("Import Error", f"Could not read the file.\n{e}")

# --- THE LOGIC (The Master Print Loop) ---
is_printing = False

def execute_print_loop():
    global is_printing
    try:
        # 1. Gather all settings
        x_start = float(x_start_entry.get())
        y_start = float(y_start_entry.get())
        x_dist = float(x_dist_entry.get())
        y_dist = float(y_dist_entry.get())
        
        z_step = float(z_step_entry.get())
        z_layers = int(z_count_entry.get())
        speed = int(work_speed_entry.get())
        
        valve_port = valve_com_combo.get()
        motor_port = motor_com_combo.get()
        ch_num = channel_combo.get().split()[1]
        pulse_val = pulse_entry.get()
        valve_command = f"${ch_num},PULSE,{pulse_val}"
        
        print("\n=== INITIATING 3D PRINT SEQUENCE ===")
        print(f"Connecting to Motors on {motor_port} and Valves on {valve_port}...")
        
        # NOTE: Keeping serial connections as "None" for now so you can test it 
        # without crashing if the USBs aren't plugged in! 
        motor_serial = None 
        valve_serial = None
        
        # try:
        #     motor_serial = serial.Serial(motor_port, 115200, timeout=2)
        #     valve_serial = serial.Serial(valve_port, 115200, timeout=2)
        #     time.sleep(2) # Give boards time to wake up
        # except:
        #     print("WARNING: Hardware not found. Running in SIMULATION MODE.")
            
        # 2. Start the Z-Layer Loop
        for current_layer in range(z_layers):
            if not is_printing: break
            
            # Lift the Z axis for the new layer
            current_z = current_layer * z_step
            print(f"\n--- Layer {current_layer + 1}/{z_layers} ---")
            send_motor_command(motor_serial, f"G0 Z{current_z} F200")
            time.sleep(0.5) 
            
            # 3. Scan the Matrix (Row by Row)
            for r in range(len(drop_matrix)):
                if not is_printing: break
                for c in range(len(drop_matrix[r])):
                    if not is_printing: break
                    
                    drops_needed = int(drop_matrix[r][c].get())
                    
                    if drops_needed > 0:
                        # Calculate exact millimeter coordinates
                        target_x = x_start + (c * x_dist)
                        target_y = y_start + (r * y_dist)
                        
                        # Command 1: Move the Stage!
                        gcode_move = f"G0 X{target_x} Y{target_y} F{speed}"
                        send_motor_command(motor_serial, gcode_move)
                        
                        # Wait for the stage to arrive (In the real world, wait for 'ok' from motor)
                        time.sleep(0.5) 
                        
                        # Command 2: Fire the Valve!
                        for _ in range(drops_needed):
                            if not is_printing: break
                            send_valve_command(valve_serial, valve_command)
                            time.sleep(0.05) # Tiny delay between droplets
                            
        if is_printing:
            print("\n=== PRINT COMPLETE ===")
            status_var.set("Status: Print Complete")
            progress_bar['value'] = 100
        else:
            print("\n=== PRINT ABORTED ===")
            
        is_printing = False

    except Exception as e:
        print(f"Print Error: {e}")
        status_var.set("Status: Error during print")
        is_printing = False

def start_print_job():
    global is_printing
    if is_printing: return
    is_printing = True
    status_var.set("Status: Printing...")
    progress_bar['value'] = 0
    threading.Thread(target=execute_print_loop, daemon=True).start()

def stop_print_job():
    global is_printing
    is_printing = False
    status_var.set("Status: Stopping motors...")

def open_lab_website(event):
    webbrowser.open_new("https://labs.utdallas.edu/hbl/")
def jump_to_settings():
    notebook.select(tab_setting)


# --- THE VISUALS (Layout) ---
root = tk.Tk()
root.title("Bioprinting Technologies Demo") 
root.geometry("950x750") 

notebook = ttk.Notebook(root)
notebook.pack(fill="both", expand=True, padx=15, pady=15)

tab_home = ttk.Frame(notebook)
tab_print = ttk.Frame(notebook)
tab_edit = ttk.Frame(notebook)
tab_setting = ttk.Frame(notebook)

notebook.add(tab_home, text=" Home ")
notebook.add(tab_print, text=" Print Control ")
notebook.add(tab_edit, text=" Pattern Editor ")
notebook.add(tab_setting, text=" Hardware Setup ")

# --- 0. HOME TAB ---
notebook.select(tab_home)
try:
    bg_image = Image.open("bg.png").resize((950, 750))
    bg_photo = ImageTk.PhotoImage(bg_image)
    bg_label = tk.Label(tab_home, image=bg_photo)
    bg_label.image = bg_photo 
    bg_label.place(x=0, y=0, relwidth=1, relheight=1)
except: pass

home_wrapper = ttk.Frame(tab_home)
home_wrapper.place(relx=0.5, rely=0.5, anchor="center")
ttk.Label(home_wrapper, text="Bioprinting Technologies", font=("Segoe UI", 42, "bold"), foreground="#4DA8DA").pack(pady=(20, 5))
ttk.Label(home_wrapper, text="Hybrid Bioprinting Lab Microfluidic Control System", font=("Segoe UI", 16, "italic")).pack(pady=(0, 10))
link_label = ttk.Label(home_wrapper, text="🔗 labs.utdallas.edu/hbl", font=("Segoe UI", 11, "underline"), cursor="hand2", foreground="#4DA8DA")
link_label.pack(pady=(0, 20)); link_label.bind("<Button-1>", open_lab_website) 

dashboard_frame = ttk.Frame(home_wrapper); dashboard_frame.pack(pady=20)
card1 = ttk.LabelFrame(dashboard_frame, text="System Status"); card1.grid(row=0, column=0, padx=10, ipadx=20, ipady=10)
sys_status_var = tk.StringVar(value="Hardware: OFFLINE")
sys_status_label = ttk.Label(card1, textvariable=sys_status_var, font=("Segoe UI", 12, "bold"), foreground="#FF6B6B"); sys_status_label.pack(pady=10)
card2 = ttk.LabelFrame(dashboard_frame, text="Current Configuration"); card2.grid(row=0, column=1, padx=10, ipadx=20, ipady=10)
ttk.Label(card2, text="Active Channels: 4", font=("Segoe UI", 11)).pack(pady=2)
ttk.Label(card2, text="Print Mode: Matrix (DoD)", font=("Segoe UI", 11)).pack(pady=2)
card3 = ttk.LabelFrame(dashboard_frame, text="Translation Stages"); card3.grid(row=0, column=2, padx=10, ipadx=20, ipady=10)
ttk.Label(card3, text="Thorlabs XYZ: Waiting", font=("Segoe UI", 11)).pack(pady=10)

ttk.Button(home_wrapper, text="INITIALIZE SYSTEM", command=jump_to_settings, style="Accent.TButton", width=30).pack(pady=30, ipady=10)
ttk.Label(home_wrapper, text="Developed by Hybrid Bioprinting Lab - Jiannan Li (PI) - University of Texas at Dallas", font=("Segoe UI", 9)).pack(side="bottom", pady=(20, 20))

# --- 1. PRINT TAB ---
action_frame = ttk.Frame(tab_print); action_frame.pack(fill="x", padx=20, pady=15)
ttk.Button(action_frame, text="▶ START PRINT", command=start_print_job, style="Accent.TButton").grid(row=0, column=0, padx=5)
ttk.Button(action_frame, text="⏸ Pause").grid(row=0, column=1, padx=5)
ttk.Button(action_frame, text="⏹ STOP", command=stop_print_job).grid(row=0, column=3, padx=5)

motors_frame = ttk.Frame(tab_print); motors_frame.pack(fill="x", padx=10, pady=20); motors_frame.columnconfigure((0,1,2), weight=1)
def create_motor_panel(parent, col, axis_name):
    panel = ttk.LabelFrame(parent, text=f"{axis_name} Axis Motor (Thorlabs)"); panel.grid(row=0, column=col, padx=10, sticky="nsew", ipadx=10, ipady=10)
    ttk.Label(panel, text="Position (mm)", font=("Segoe UI", 10)).pack(pady=(10,0))
    ttk.Label(panel, text="0.000", font=("Segoe UI", 28, "bold"), foreground="#4DA8DA").pack(pady=5)
    ctrl_frame = ttk.Frame(panel); ctrl_frame.pack(pady=10)
    ttk.Button(ctrl_frame, text="Home/Zero").grid(row=0, column=0, columnspan=2, pady=5, sticky="ew")
    ttk.Button(ctrl_frame, text="Jog ◀").grid(row=1, column=0, padx=2)
    ttk.Button(ctrl_frame, text="▶ Jog").grid(row=1, column=1, padx=2)
create_motor_panel(motors_frame, 0, "X"); create_motor_panel(motors_frame, 1, "Y"); create_motor_panel(motors_frame, 2, "Z")

progress_frame = ttk.Frame(tab_print); progress_frame.pack(fill="x", side="bottom", padx=20, pady=20)
status_var = tk.StringVar(value="Status: Ready to Print")
ttk.Label(progress_frame, textvariable=status_var, font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=5)
progress_bar = ttk.Progressbar(progress_frame, orient="horizontal", mode="determinate", value=0)
progress_bar.pack(fill="x", ipady=5)

# --- 2. EDIT TAB ---
control_frame = ttk.LabelFrame(tab_edit, text="Grid Controls"); control_frame.pack(fill="x", padx=20, pady=15)
ttk.Label(control_frame, text="Rows:").grid(row=0, column=0, padx=5, pady=10)
rows_entry = ttk.Entry(control_frame, width=5); rows_entry.insert(0, "3"); rows_entry.grid(row=0, column=1, padx=5, pady=10)
ttk.Label(control_frame, text="Cols:").grid(row=0, column=2, padx=5, pady=10)
cols_entry = ttk.Entry(control_frame, width=5); cols_entry.insert(0, "3"); cols_entry.grid(row=0, column=3, padx=5, pady=10)
ttk.Button(control_frame, text="Generate Blank Grid", command=generate_dynamic_grid).grid(row=0, column=4, padx=15, pady=10)
ttk.Button(control_frame, text="Import from Excel (.CSV)", command=import_from_excel, style="Accent.TButton").grid(row=0, column=5, padx=5, pady=10)

matrix_frame = ttk.LabelFrame(tab_edit, text="Drop Pattern Map"); matrix_frame.pack(padx=20, pady=10)
generate_dynamic_grid()

# --- 3. SETTING TAB ---
dim_frame = ttk.LabelFrame(tab_setting, text="Dimension Setting"); dim_frame.pack(fill="x", padx=10, pady=10)
x_dist_entry = ttk.Entry(dim_frame, width=15); x_dist_entry.insert(0, "1"); x_dist_entry.grid(row=0, column=0, padx=5, pady=(5, 0))
y_dist_entry = ttk.Entry(dim_frame, width=15); y_dist_entry.insert(0, "1"); y_dist_entry.grid(row=0, column=1, padx=5, pady=(5, 0))
x_start_entry = ttk.Entry(dim_frame, width=15); x_start_entry.insert(0, "35"); x_start_entry.grid(row=0, column=2, padx=5, pady=(5, 0))
y_start_entry = ttk.Entry(dim_frame, width=15); y_start_entry.insert(0, "55"); y_start_entry.grid(row=0, column=3, padx=5, pady=(5, 0))
ttk.Label(dim_frame, text="X Distance").grid(row=1, column=0, padx=5, pady=(0, 5))
ttk.Label(dim_frame, text="Y Distance").grid(row=1, column=1, padx=5, pady=(0, 5))
ttk.Label(dim_frame, text="X Start").grid(row=1, column=2, padx=5, pady=(0, 5))
ttk.Label(dim_frame, text="Y Start").grid(row=1, column=3, padx=5, pady=(0, 5))

ink_frame = ttk.LabelFrame(tab_setting, text="Inkjet Setting"); ink_frame.pack(fill="x", padx=10, pady=10)
solution_combo = ttk.Combobox(ink_frame, values=["Water", "Bioink", "Buffer"], width=12); solution_combo.grid(row=0, column=0, padx=5, pady=(5, 0))
ttk.Label(ink_frame, text="Solution").grid(row=1, column=0, padx=5, pady=(0, 5))
channel_combo = ttk.Combobox(ink_frame, values=["Channel 1", "Channel 2", "Channel 3", "Channel 4"], width=12); channel_combo.current(0); channel_combo.grid(row=0, column=1, padx=5, pady=(5, 0))
ttk.Label(ink_frame, text="Channel").grid(row=1, column=1, padx=5, pady=(0, 5))
x_rel_entry = ttk.Entry(ink_frame, width=12); x_rel_entry.grid(row=0, column=2, padx=5, pady=(5, 0))
ttk.Label(ink_frame, text="X Relative").grid(row=1, column=2, padx=5, pady=(0, 5))
y_rel_entry = ttk.Entry(ink_frame, width=12); y_rel_entry.grid(row=0, column=3, padx=5, pady=(5, 0))
ttk.Label(ink_frame, text="Y Relative").grid(row=1, column=3, padx=5, pady=(0, 5))
freq_entry = ttk.Entry(ink_frame, width=12); freq_entry.insert(0, "100"); freq_entry.grid(row=0, column=4, padx=5, pady=(5, 0))
ttk.Label(ink_frame, text="Frequency (Hz)").grid(row=1, column=4, padx=5, pady=(0, 5))
pulse_entry = ttk.Entry(ink_frame, width=12); pulse_entry.insert(0, "2000"); pulse_entry.grid(row=0, column=5, padx=5, pady=(5, 0))
ttk.Label(ink_frame, text="Pulse Width (us)").grid(row=1, column=5, padx=5, pady=(0, 5))
ttk.Button(ink_frame, text="Apply & Test Valve", command=test_inkjet_hardware, style="Accent.TButton").grid(row=0, column=6, rowspan=2, padx=15, pady=5)

print3d_frame = ttk.LabelFrame(tab_setting, text="3D Printing Setting"); print3d_frame.pack(fill="x", padx=10, pady=10)
side_len_entry = ttk.Entry(print3d_frame, width=15); side_len_entry.grid(row=0, column=0, padx=5, pady=(5, 0))
ttk.Label(print3d_frame, text="Side Length").grid(row=1, column=0, padx=5, pady=(0, 5))
z_step_entry = ttk.Entry(print3d_frame, width=15); z_step_entry.insert(0, "0.5"); z_step_entry.grid(row=0, column=1, padx=5, pady=(5, 0))
ttk.Label(print3d_frame, text="Z Step (mm)").grid(row=1, column=1, padx=5, pady=(0, 5))
z_count_entry = ttk.Entry(print3d_frame, width=15); z_count_entry.insert(0, "1"); z_count_entry.grid(row=0, column=2, padx=5, pady=(5, 0))
ttk.Label(print3d_frame, text="Z Layer Count").grid(row=1, column=2, padx=5, pady=(0, 5))

stage_frame = ttk.LabelFrame(tab_setting, text="Stage & Connection Setting"); stage_frame.pack(fill="x", padx=10, pady=10)
stage_frame.columnconfigure((3, 4), weight=1) 
idle_speed_entry = ttk.Entry(stage_frame, width=10); idle_speed_entry.insert(0, "300"); idle_speed_entry.grid(row=0, column=0, padx=5, pady=(5, 0))
ttk.Label(stage_frame, text="Idle Speed").grid(row=1, column=0, padx=5, pady=(0, 5))
work_speed_entry = ttk.Entry(stage_frame, width=10); work_speed_entry.insert(0, "300"); work_speed_entry.grid(row=0, column=1, padx=5, pady=(5, 0))
ttk.Label(stage_frame, text="Work Speed").grid(row=1, column=1, padx=5, pady=(0, 5))

# ---> NEW: TWO COM PORT MENUS! <---
motor_com_combo = ttk.Combobox(stage_frame, values=["COM1", "COM2", "COM3", "COM4", "COM5", "COM6"], width=10)
motor_com_combo.current(2); motor_com_combo.grid(row=0, column=3, padx=(15, 5), pady=(5, 0), sticky="e")
ttk.Label(stage_frame, text="MOTOR COM Port").grid(row=1, column=3, padx=(15, 5), pady=(0, 5), sticky="e")

valve_com_combo = ttk.Combobox(stage_frame, values=["COM1", "COM2", "COM3", "COM4", "COM5", "COM6"], width=10)
valve_com_combo.current(3); valve_com_combo.grid(row=0, column=4, padx=5, pady=(5, 0), sticky="e")
ttk.Label(stage_frame, text="VALVE COM Port").grid(row=1, column=4, padx=5, pady=(0, 5), sticky="e")

sv_ttk.set_theme("dark") 
root.mainloop()