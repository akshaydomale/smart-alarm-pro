import threading
import time
from datetime import datetime, timedelta
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import winsound
import sqlite3
import json
import os

# ---------------- DATABASE ----------------
class Database:
    def __init__(self):
        if os.path.exists("alarms.db"):
            try:
                os.remove("alarms.db")
            except:
                pass
        
        self.conn = sqlite3.connect("alarms.db")
        self.cursor = self.conn.cursor()
        self.create_tables()
    
    def create_tables(self):
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS alarms (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            time TEXT NOT NULL,
            message TEXT NOT NULL,
            priority TEXT NOT NULL,
            repeat_days TEXT,
            active INTEGER DEFAULT 1,
            ringtone TEXT,
            triggered_count INTEGER DEFAULT 0
        )
        """)
        self.conn.commit()
    
    def save_alarm(self, time, msg, priority, repeat_days, ringtone):
        self.cursor.execute(
            "INSERT INTO alarms (time, message, priority, repeat_days, active, ringtone) VALUES (?, ?, ?, ?, 1, ?)",
            (time, msg, priority, json.dumps(repeat_days), ringtone)
        )
        self.conn.commit()
        return self.cursor.lastrowid
    
    def delete_alarm(self, alarm_id):
        self.cursor.execute("DELETE FROM alarms WHERE id=?", (alarm_id,))
        self.conn.commit()
    
    def update_alarm_status(self, alarm_id, active):
        self.cursor.execute("UPDATE alarms SET active=? WHERE id=?", (active, alarm_id))
        self.conn.commit()
    
    def get_all_alarms(self):
        self.cursor.execute("SELECT id, time, message, priority, repeat_days, active, ringtone, triggered_count FROM alarms ORDER BY time")
        return self.cursor.fetchall()
    
    def increment_trigger_count(self, alarm_id):
        self.cursor.execute("UPDATE alarms SET triggered_count = triggered_count + 1 WHERE id=?", (alarm_id,))
        self.conn.commit()
    
    def close(self):
        if self.conn:
            self.conn.close()

# ---------------- ALARM MANAGER ----------------
class AlarmManager:
    def __init__(self, db, root):
        self.db = db
        self.alarms = []
        self.running = True
        self.root = root
        self.callback = None
        self.load_alarms()
    
    def set_callback(self, callback):
        self.callback = callback
    
    def load_alarms(self):
        self.alarms = []
        try:
            for row in self.db.get_all_alarms():
                self.alarms.append({
                    'id': row[0],
                    'time': row[1],
                    'msg': row[2],
                    'priority': row[3],
                    'repeat_days': json.loads(row[4]) if row[4] else [],
                    'active': row[5],
                    'ringtone': row[6] if len(row) > 6 else None,
                    'triggered_count': row[7] if len(row) > 7 else 0
                })
        except Exception as e:
            print(f"Error loading alarms: {e}")
        
        if self.callback:
            self.callback()
    
    def add_alarm(self, time, msg, priority, repeat_days, ringtone):
        alarm_id = self.db.save_alarm(time, msg, priority, repeat_days, ringtone)
        self.alarms.append({
            'id': alarm_id,
            'time': time,
            'msg': msg,
            'priority': priority,
            'repeat_days': repeat_days,
            'active': 1,
            'ringtone': ringtone,
            'triggered_count': 0
        })
        if self.callback:
            self.callback()
        return alarm_id
    
    def delete_alarm(self, alarm_id):
        self.db.delete_alarm(alarm_id)
        self.alarms = [a for a in self.alarms if a['id'] != alarm_id]
        if self.callback:
            self.callback()
    
    def toggle_alarm(self, alarm_id):
        alarm = next((a for a in self.alarms if a['id'] == alarm_id), None)
        if alarm:
            alarm['active'] = 1 - alarm['active']
            self.db.update_alarm_status(alarm_id, alarm['active'])
            if self.callback:
                self.callback()
    
    def check_alarms(self):
        last_triggered = {}
        
        while self.running:
            try:
                now = datetime.now()
                current_time = now.strftime("%H:%M")
                current_weekday = now.weekday()
                
                for alarm in self.alarms:
                    if not alarm['active']:
                        continue
                    
                    repeat_days = alarm['repeat_days']
                    if repeat_days and len(repeat_days) > 0:
                        if current_weekday not in repeat_days:
                            continue
                    
                    if alarm['time'] == current_time:
                        if alarm['id'] in last_triggered:
                            last_trigger = last_triggered[alarm['id']]
                            if (now - last_trigger).seconds < 60:
                                continue
                        
                        last_triggered[alarm['id']] = now
                        self.root.after(0, lambda a=alarm: self.trigger_alarm(a))
                
                time.sleep(10)
            except Exception as e:
                print(f"Error in check_alarms: {e}")
                time.sleep(5)
    
    def play_custom_sound(self, filepath):
        """Play custom sound file using winsound (WAV only) or fallback to beep"""
        try:
            if filepath and filepath.lower().endswith('.wav'):
                winsound.PlaySound(filepath, winsound.SND_FILENAME | winsound.SND_ASYNC)
                time.sleep(2)
                winsound.PlaySound(None, winsound.SND_PURGE)
            else:
                for _ in range(3):
                    winsound.Beep(1000, 500)
                    time.sleep(0.2)
        except Exception as e:
            print(f"Error playing sound: {e}")
            for _ in range(3):
                winsound.Beep(1000, 500)
                time.sleep(0.2)
    
    def trigger_alarm(self, alarm):
        try:
            # Update trigger count
            self.db.increment_trigger_count(alarm['id'])
            alarm['triggered_count'] += 1
            
            # Play sound based on priority or custom ringtone
            if alarm.get('ringtone') and os.path.exists(alarm['ringtone']):
                threading.Thread(target=self.play_custom_sound, args=(alarm['ringtone'],), daemon=True).start()
            else:
                beep_freq = 1000 if alarm['priority'] == 'High' else 800 if alarm['priority'] == 'Medium' else 600
                for _ in range(5):
                    winsound.Beep(beep_freq, 500)
                    time.sleep(0.2)
            
            # Show dialog
            self.show_alarm_dialog(alarm)
            
        except Exception as e:
            print(f"Error triggering alarm: {e}")
    
    def show_alarm_dialog(self, alarm):
        try:
            dialog = tk.Toplevel(self.root)
            dialog.title("🚨 ALARM!")
            dialog.geometry("550x550")
            dialog.configure(bg='#2e2e3e')
            dialog.attributes('-topmost', True)
            
            dialog.update_idletasks()
            x = (dialog.winfo_screenwidth() // 2) - (550 // 2)
            y = (dialog.winfo_screenheight() // 2) - (550 // 2)
            dialog.geometry(f'550x550+{x}+{y}')
            
            colors = {'High': '#ff4444', 'Medium': '#ffaa44', 'Low': '#44ff44'}
            
            icon_label = tk.Label(dialog, text="⏰", font=("Arial", 72), bg='#2e2e3e')
            icon_label.pack(pady=20)
            
            def flash_icon(count=0):
                if count < 10:
                    current_color = icon_label.cget('fg')
                    new_color = colors.get(alarm['priority'], 'white') if current_color != colors.get(alarm['priority'], 'white') else '#2e2e3e'
                    icon_label.config(fg=new_color)
                    dialog.after(300, lambda: flash_icon(count + 1))
            
            flash_icon()
            
            tk.Label(dialog, text="TIME'S UP!", font=("Arial", 24, "bold"),
                    bg='#2e2e3e', fg=colors.get(alarm['priority'], 'white')).pack(pady=10)
            
            msg_frame = tk.Frame(dialog, bg='#2e2e3e')
            msg_frame.pack(pady=15, padx=20, fill=tk.BOTH)
            
            tk.Label(msg_frame, text="📝 MESSAGE:", font=("Arial", 12, "bold"),
                    bg='#2e2e3e', fg='#aaa').pack()
            
            tk.Label(msg_frame, text=alarm['msg'], font=("Arial", 12),
                    bg='#2e2e3e', fg='white', wraplength=450, justify=tk.CENTER).pack(pady=5)
            
            tk.Label(dialog, text=f"⭐ Priority: {alarm['priority']}", font=("Arial", 11),
                    bg='#2e2e3e', fg='#aaa').pack(pady=5)
            
            tk.Label(dialog, text=f"📊 Times Triggered: {alarm['triggered_count']}", font=("Arial", 10),
                    bg='#2e2e3e', fg='#888').pack(pady=2)
            
            if alarm.get('ringtone'):
                tk.Label(dialog, text=f"🎵 Custom Ringtone: {os.path.basename(alarm['ringtone'])}", 
                        font=("Arial", 9), bg='#2e2e3e', fg='#888').pack(pady=2)
            
            button_frame = tk.Frame(dialog, bg='#2e2e3e')
            button_frame.pack(pady=25)
            
            def snooze_action(minutes):
                snooze_time = (datetime.now() + timedelta(minutes=minutes)).strftime("%H:%M")
                self.add_alarm(snooze_time, f"[Snoozed] {alarm['msg']}", 
                              alarm['priority'], [], alarm.get('ringtone'))
                dialog.destroy()
                messagebox.showinfo("Snooze Set", f"⏰ Alarm will ring again at {snooze_time}")
            
            def stop_action():
                dialog.destroy()
            
            tk.Button(button_frame, text="😴 Snooze 5min", bg="#ffaa44", fg="white",
                     font=("Arial", 11, "bold"), padx=20, pady=8,
                     command=lambda: snooze_action(5)).pack(side=tk.LEFT, padx=8)
            
            tk.Button(button_frame, text="💤 Snooze 10min", bg="#ff8844", fg="white",
                     font=("Arial", 11, "bold"), padx=20, pady=8,
                     command=lambda: snooze_action(10)).pack(side=tk.LEFT, padx=8)
            
            tk.Button(button_frame, text="⏹️ STOP", bg="#ff4444", fg="white",
                     font=("Arial", 11, "bold"), padx=25, pady=8,
                     command=stop_action).pack(side=tk.LEFT, padx=8)
            
            def keep_beeping():
                if dialog.winfo_exists():
                    if alarm.get('ringtone'):
                        winsound.Beep(1000, 200)
                    else:
                        beep_freq = 1000 if alarm['priority'] == 'High' else 800 if alarm['priority'] == 'Medium' else 600
                        winsound.Beep(beep_freq, 200)
                    dialog.after(1500, keep_beeping)
            
            keep_beeping()
            dialog.after(120000, dialog.destroy)
        except Exception as e:
            print(f"Error showing dialog: {e}")

# ---------------- MODERN GUI ----------------
class ModernAlarmApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("🎯 Smart Alarm Pro - Premium Edition")
        self.root.geometry("1000x750")
        self.root.configure(bg='#1e1e2e')
        
        self.ringtone_path = None
        self.theme = "dark"
        
        self.center_window()
        self.db = Database()
        self.setup_ui()
        
        self.alarm_manager = AlarmManager(self.db, self.root)
        self.alarm_manager.set_callback(self.refresh_alarm_list)
        
        self.thread = threading.Thread(target=self.alarm_manager.check_alarms, daemon=True)
        self.thread.start()
        
        self.update_clock()
        self.refresh_alarm_list()
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.add_test_button()
    
    def add_test_button(self):
        test_frame = tk.Frame(self.root, bg='#1e1e2e')
        test_frame.pack(side=tk.BOTTOM, pady=5)
        
        tk.Button(test_frame, text="🔔 TEST ALARM (30 sec)", bg="#9C27B0", fg="white",
                 font=("Arial", 10), command=self.add_test_alarm).pack(side=tk.LEFT, padx=5)
        
        tk.Button(test_frame, text="🎵 Test Ringtone", bg="#FF5722", fg="white",
                 font=("Arial", 10), command=self.test_ringtone).pack(side=tk.LEFT, padx=5)
    
    def test_ringtone(self):
        if self.ringtone_path and os.path.exists(self.ringtone_path):
            try:
                if self.ringtone_path.lower().endswith('.wav'):
                    winsound.PlaySound(self.ringtone_path, winsound.SND_FILENAME | winsound.SND_ASYNC)
                    messagebox.showinfo("Testing", "Playing ringtone...")
                    self.root.after(2000, lambda: winsound.PlaySound(None, winsound.SND_PURGE))
                else:
                    messagebox.showwarning("Warning", "Only WAV files supported for preview. MP3 will work as beep fallback.")
            except:
                messagebox.showerror("Error", "Cannot play this audio format")
        else:
            messagebox.showinfo("Info", "No ringtone selected. Select one using 'Choose Ringtone' button.")
    
    def add_test_alarm(self):
        test_time = (datetime.now() + timedelta(seconds=30)).strftime("%H:%M")
        self.alarm_manager.add_alarm(test_time, "🔔 TEST ALARM! This is a test notification! 🔔", "High", [], self.ringtone_path)
        messagebox.showinfo("Test Alarm", f"Test alarm set for {test_time} (30 seconds from now)")
    
    def on_closing(self):
        self.alarm_manager.running = False
        self.db.close()
        self.root.destroy()
    
    def center_window(self):
        self.root.update_idletasks()
        width = 1000
        height = 750
        x = (self.root.winfo_screenwidth() // 2) - (width // 2)
        y = (self.root.winfo_screenheight() // 2) - (height // 2)
        self.root.geometry(f'{width}x{height}+{x}+{y}')
    
    def update_clock(self):
        current_time = datetime.now().strftime("%H:%M:%S")
        current_date = datetime.now().strftime("%A, %B %d, %Y")
        self.clock_label.config(text=f"🕐 {current_time}\n📅 {current_date}")
        self.root.after(1000, self.update_clock)
    
    def choose_ringtone(self):
        file = filedialog.askopenfilename(
            title="Select Ringtone",
            filetypes=[("WAV Audio", "*.wav"), ("MP3 Audio", "*.mp3"), ("All Files", "*.*")]
        )
        if file:
            self.ringtone_path = file
            messagebox.showinfo("Selected", f"Ringtone selected!\n{os.path.basename(file)}\n\nNote: For best results, use WAV files.")
            self.status_bar.config(text=f"🎵 Ringtone: {os.path.basename(file)}")
    
    def toggle_theme(self):
        if self.theme == "dark":
            self.root.configure(bg="white")
            self.theme = "light"
            self.status_bar.config(text="🌞 Light theme activated")
        else:
            self.root.configure(bg="#1e1e2e")
            self.theme = "dark"
            self.status_bar.config(text="🌙 Dark theme activated")
    
    def show_analytics(self):
        total_alarms = len(self.alarm_manager.alarms)
        total_triggered = sum(a.get('triggered_count', 0) for a in self.alarm_manager.alarms)
        priority_counts = {'High': 0, 'Medium': 0, 'Low': 0}
        for alarm in self.alarm_manager.alarms:
            priority_counts[alarm['priority']] += 1
        
        ringtone_count = sum(1 for a in self.alarm_manager.alarms if a.get('ringtone'))
        
        analytics_msg = f"""📊 ALARM ANALYTICS
{'='*40}

📌 Total Alarms: {total_alarms}
✅ Triggered Count: {total_triggered}
⏰ Active Alarms: {sum(1 for a in self.alarm_manager.alarms if a['active'])}
🎵 Alarms with Ringtone: {ringtone_count}

📈 Priority Distribution:
   🔴 High: {priority_counts['High']}
   🟡 Medium: {priority_counts['Medium']}
   🟢 Low: {priority_counts['Low']}
"""
        messagebox.showinfo("Analytics", analytics_msg)
    
    def setup_ui(self):
        # Header
        header_frame = tk.Frame(self.root, bg='#2e2e3e', height=120)
        header_frame.pack(fill=tk.X)
        header_frame.pack_propagate(False)
        
        title_label = tk.Label(header_frame, text="🎯 SMART ALARM PRO", 
                              font=("Arial", 28, "bold"),
                              bg='#2e2e3e', fg='white')
        title_label.place(x=30, y=35)
        
        self.clock_label = tk.Label(header_frame, font=("Arial", 13, "bold"),
                                    bg='#2e2e3e', fg='#4CAF50', justify=tk.RIGHT)
        self.clock_label.place(x=750, y=35)
        
        # Top control buttons
        control_top_frame = tk.Frame(self.root, bg='#1e1e2e')
        control_top_frame.pack(pady=10)
        
        tk.Button(control_top_frame, text="🌙 Toggle Theme", bg="#9C27B0", fg="white",
                 font=("Arial", 10), command=self.toggle_theme).pack(side=tk.LEFT, padx=5)
        
        tk.Button(control_top_frame, text="📊 Show Analytics", bg="#2196F3", fg="white",
                 font=("Arial", 10), command=self.show_analytics).pack(side=tk.LEFT, padx=5)
        
        # Main container
        main_container = tk.Frame(self.root, bg='#1e1e2e')
        main_container.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)
        
        # Left panel
        left_panel = tk.Frame(main_container, bg='#2e2e3e', relief=tk.RAISED, bd=1)
        left_panel.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))
        
        tk.Label(left_panel, text="➕ ADD NEW ALARM", font=("Arial", 18, "bold"),
                bg='#2e2e3e', fg='white').pack(pady=20)
        
        form_frame = tk.Frame(left_panel, bg='#2e2e3e')
        form_frame.pack(pady=20, padx=30, fill=tk.BOTH, expand=True)
        
        # Time
        tk.Label(form_frame, text="⏰ Time (HH:MM)", bg='#2e2e3e', fg='#aaa',
                font=("Arial", 12)).pack(anchor=tk.W, pady=(10,5))
        self.time_entry = tk.Entry(form_frame, font=("Arial", 14), bg='#3e3e4e',
                                   fg='white', insertbackground='white')
        self.time_entry.pack(fill=tk.X, pady=(0,15))
        default_time = (datetime.now() + timedelta(minutes=1)).strftime("%H:%M")
        self.time_entry.insert(0, default_time)
        
        # Message
        tk.Label(form_frame, text="📝 Message", bg='#2e2e3e', fg='#aaa',
                font=("Arial", 12)).pack(anchor=tk.W, pady=(10,5))
        self.message_entry = tk.Entry(form_frame, font=("Arial", 14), bg='#3e3e4e',
                                     fg='white', insertbackground='white')
        self.message_entry.pack(fill=tk.X, pady=(0,15))
        self.message_entry.insert(0, "Wake up! Time to start your day!")
        
        # Priority
        tk.Label(form_frame, text="⚡ Priority", bg='#2e2e3e', fg='#aaa',
                font=("Arial", 12)).pack(anchor=tk.W, pady=(10,5))
        
        self.priority_var = tk.StringVar(value="Medium")
        priority_frame = tk.Frame(form_frame, bg='#2e2e3e')
        priority_frame.pack(fill=tk.X, pady=(0,15))
        
        priorities = [("🔴 High", "High"), ("🟡 Medium", "Medium"), ("🟢 Low", "Low")]
        for text, value in priorities:
            tk.Radiobutton(priority_frame, text=text, variable=self.priority_var,
                          value=value, bg='#2e2e3e', fg='white',
                          selectcolor='#2e2e3e', font=("Arial", 11)).pack(side=tk.LEFT, padx=15)
        
        # Repeat
        tk.Label(form_frame, text="🔄 Repeat on", bg='#2e2e3e', fg='#aaa',
                font=("Arial", 12)).pack(anchor=tk.W, pady=(10,5))
        
        self.repeat_vars = {}
        days_frame = tk.Frame(form_frame, bg='#2e2e3e')
        days_frame.pack(fill=tk.X, pady=(0,20))
        
        days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
        for day in days:
            var = tk.BooleanVar()
            self.repeat_vars[day] = var
            tk.Checkbutton(days_frame, text=day, variable=var,
                          bg='#2e2e3e', fg='white', selectcolor='#2e2e3e',
                          font=("Arial", 10)).pack(side=tk.LEFT, padx=8)
        
        # Ringtone button
        tk.Button(form_frame, text="🎵 Choose Ringtone", bg="#9c27b0", fg="white",
                 font=("Arial", 11), command=self.choose_ringtone).pack(fill=tk.X, pady=5)
        
        # Add button
        tk.Button(form_frame, text="🚀 ADD ALARM", bg="#4CAF50", fg="white",
                 font=("Arial", 14, "bold"), height=2, 
                 command=self.add_alarm).pack(fill=tk.X, pady=(20,10))
        
        # Right panel
        right_panel = tk.Frame(main_container, bg='#2e2e3e', relief=tk.RAISED, bd=1)
        right_panel.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        
        tk.Label(right_panel, text="📋 MY ALARMS", font=("Arial", 18, "bold"),
                bg='#2e2e3e', fg='white').pack(pady=20)
        
        # Treeview
        columns = ('ID', 'Time', 'Message', 'Priority', 'Repeat', 'Triggered', 'Status')
        self.tree = ttk.Treeview(right_panel, columns=columns, show='headings', height=18)
        
        self.tree.heading('ID', text='ID')
        self.tree.heading('Time', text='Time')
        self.tree.heading('Message', text='Message')
        self.tree.heading('Priority', text='Priority')
        self.tree.heading('Repeat', text='Repeat')
        self.tree.heading('Triggered', text='Triggered')
        self.tree.heading('Status', text='Status')
        
        self.tree.column('ID', width=50, anchor='center')
        self.tree.column('Time', width=80, anchor='center')
        self.tree.column('Message', width=250)
        self.tree.column('Priority', width=100, anchor='center')
        self.tree.column('Repeat', width=150, anchor='center')
        self.tree.column('Triggered', width=80, anchor='center')
        self.tree.column('Status', width=100, anchor='center')
        
        scrollbar = ttk.Scrollbar(right_panel, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(10,0), pady=10)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y, pady=10)
        
        # Control buttons
        control_frame = tk.Frame(right_panel, bg='#2e2e3e')
        control_frame.pack(pady=15)
        
        tk.Button(control_frame, text="🗑️ Delete Selected", bg="#f44336", fg="white",
                 font=("Arial", 11), padx=20, pady=5,
                 command=self.delete_alarm).pack(side=tk.LEFT, padx=8)
        
        tk.Button(control_frame, text="⏸️ Toggle Status", bg="#ff9800", fg="white",
                 font=("Arial", 11), padx=20, pady=5,
                 command=self.toggle_alarm).pack(side=tk.LEFT, padx=8)
        
        tk.Button(control_frame, text="🔄 Refresh", bg="#2196F3", fg="white",
                 font=("Arial", 11), padx=20, pady=5,
                 command=self.refresh_alarm_list).pack(side=tk.LEFT, padx=8)
        
        # Status bar
        self.status_bar = tk.Label(self.root, text="✅ Ready - Smart Alarm Pro Active | Select WAV files for best ringtone support", 
                                   bg='#2e2e3e', fg='#aaa',
                                   font=("Arial", 9), anchor=tk.W)
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X, padx=20, pady=5)
    
    def add_alarm(self):
        time_input = self.time_entry.get().strip()
        msg = self.message_entry.get().strip()
        priority = self.priority_var.get()
        
        if not time_input or not msg:
            messagebox.showerror("Error", "⚠️ Please fill all fields!")
            return
        
        try:
            datetime.strptime(time_input, "%H:%M")
        except:
            messagebox.showerror("Error", "⚠️ Invalid time format! Use HH:MM")
            return
        
        repeat_days = [i for i, (day, var) in enumerate(self.repeat_vars.items()) if var.get()]
        self.alarm_manager.add_alarm(time_input, msg, priority, repeat_days, self.ringtone_path)
        
        self.message_entry.delete(0, tk.END)
        self.message_entry.insert(0, "Wake up! Time to start your day!")
        for var in self.repeat_vars.values():
            var.set(False)
        
        self.status_bar.config(text=f"✅ Alarm added for {time_input}")
        messagebox.showinfo("Success", f"✨ Alarm set for {time_input}!")
    
    def delete_alarm(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showerror("Error", "⚠️ Select an alarm to delete!")
            return
        
        if messagebox.askyesno("Confirm Delete", "Delete this alarm?"):
            alarm_id = self.tree.item(selected[0])['values'][0]
            self.alarm_manager.delete_alarm(alarm_id)
            self.status_bar.config(text="🗑️ Alarm deleted")
    
    def toggle_alarm(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showerror("Error", "⚠️ Select an alarm to toggle!")
            return
        
        alarm_id = self.tree.item(selected[0])['values'][0]
        self.alarm_manager.toggle_alarm(alarm_id)
        self.status_bar.config(text="🔄 Status toggled")
    
    def refresh_alarm_list(self):
        if not hasattr(self, 'tree') or not hasattr(self, 'alarm_manager'):
            return
        
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        for alarm in self.alarm_manager.alarms:
            repeat_text = ', '.join(['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][d] 
                                   for d in alarm['repeat_days']) if alarm['repeat_days'] else 'Once'
            status = "✅ Active" if alarm['active'] else "⏸️ Paused"
            priority_emoji = {'High': '🔴', 'Medium': '🟡', 'Low': '🟢'}
            priority_display = f"{priority_emoji.get(alarm['priority'], '')} {alarm['priority']}"
            
            ringtone_indicator = "🎵" if alarm.get('ringtone') else ""
            
            self.tree.insert('', tk.END, values=(
                alarm['id'], alarm['time'], 
                f"{ringtone_indicator} {alarm['msg'][:35]}" + ('...' if len(alarm['msg']) > 35 else ''),
                priority_display, repeat_text, alarm.get('triggered_count', 0), status
            ))
        
        active_count = sum(1 for a in self.alarm_manager.alarms if a['active'])
        total_triggered = sum(a.get('triggered_count', 0) for a in self.alarm_manager.alarms)
        self.status_bar.config(text=f"✅ {active_count} active | Total: {len(self.alarm_manager.alarms)} | Times Triggered: {total_triggered}")
    
    def run(self):
        """Main loop to run the application"""
        self.root.mainloop()

# ---------------- MAIN ----------------
if __name__ == "__main__":
    print("🎯 Starting Smart Alarm Pro...")
    print("=" * 50)
    print("✅ NO EXTERNAL PACKAGES NEEDED!")
    print("✅ Custom Ringtone Support (WAV files recommended)")
    print("✅ Analytics & Statistics")
    print("✅ Theme Toggle (Dark/Light)")
    print("✅ Trigger Counter")
    print("=" * 50)
    print("\n💡 TIP: For custom ringtones, use .WAV files for best results")
    print("   MP3 files will fallback to beep sounds")
    print("=" * 50)
    
    app = ModernAlarmApp()
    app.run()
