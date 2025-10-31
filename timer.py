import tkinter as tk
from tkinter import messagebox, filedialog, ttk
import csv
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP


def format_time(seconds):
    """Format seconds as HH:MM:SS"""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def money(val):
    """Format as currency"""
    return f"${Decimal(val).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)}"


class OPIBillingTimer:
    def __init__(self, root):
        self.root = root
        self.root.title("OPI Billing Timer")
        self.root.geometry("900x650")
        
        # State
        self.running = False
        self.start_time = None
        self.calls = []  # All calls: {'id', 'start', 'end', 'duration_min', 'rate', 'total'}
        self.next_id = 1
        self.tick_job = None

        # Default rate
        self.default_rate = Decimal('0.60')
        
        # Active call rate (locked at start)
        self.active_rate = None
        
        # Display persistence (keep last call visible after stop)
        self.last_display_seconds = 0
        self.last_display_earning = Decimal('0.00')

        self.setup_ui()
        self._tick()

    def setup_ui(self):
        # ========== TOP: Current Call Timer ==========
        timer_frame = tk.LabelFrame(self.root, text="Current Call Timer", font=("Arial", 11, "bold"), 
                                     bg="#ecf0f1", pady=10, padx=10)
        timer_frame.pack(fill=tk.X, padx=10, pady=10)

        # Timer display
        display_frame = tk.Frame(timer_frame, bg="#ecf0f1")
        display_frame.pack()
        
        tk.Label(display_frame, text="Time:", bg="#ecf0f1", font=("Arial", 10)).grid(row=0, column=0, sticky="e", padx=5)
        self.timer_var = tk.StringVar(value="00:00:00")
        tk.Label(display_frame, textvariable=self.timer_var, bg="#ecf0f1", fg="#2c3e50",
                 font=("Arial", 24, "bold")).grid(row=0, column=1, padx=10)

        tk.Label(display_frame, text="Earning:", bg="#ecf0f1", font=("Arial", 10)).grid(row=0, column=2, sticky="e", padx=5)
        self.earning_var = tk.StringVar(value="$0.00")
        tk.Label(display_frame, textvariable=self.earning_var, bg="#ecf0f1", fg="#27ae60",
                 font=("Arial", 24, "bold")).grid(row=0, column=3, padx=10)

        # Controls
        ctrl_frame = tk.Frame(timer_frame, bg="#ecf0f1")
        ctrl_frame.pack(pady=10)

        tk.Label(ctrl_frame, text="Rate ($/min):", bg="#ecf0f1", font=("Arial", 10)).pack(side=tk.LEFT, padx=5)
        self.rate_var = tk.StringVar(value=str(self.default_rate))
        tk.Entry(ctrl_frame, textvariable=self.rate_var, width=8, font=("Arial", 11)).pack(side=tk.LEFT, padx=5)

        self.start_btn = tk.Button(ctrl_frame, text="▶ Start Call", command=self.start_timer, 
                                    bg="#27ae60", fg="white", font=("Arial", 10, "bold"), width=12)
        self.start_btn.pack(side=tk.LEFT, padx=5)
        
        self.stop_btn = tk.Button(ctrl_frame, text="⏹ End & Log Call", command=self.stop_and_log, 
                                   bg="#e67e22", fg="white", font=("Arial", 10, "bold"), width=14, state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT, padx=5)

        # ========== MIDDLE: Call Log Table ==========
        log_frame = tk.LabelFrame(self.root, text="Call Log", font=("Arial", 11, "bold"), pady=5, padx=5)
        log_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

        # Treeview
        tree_frame = tk.Frame(log_frame)
        tree_frame.pack(fill=tk.BOTH, expand=True)

        scrollbar = ttk.Scrollbar(tree_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.tree = ttk.Treeview(tree_frame, columns=("ID", "Start", "End", "Duration", "Rate", "Total"), 
                                 show="headings", yscrollcommand=scrollbar.set, height=12)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=self.tree.yview)

        # Columns
        self.tree.heading("ID", text="#")
        self.tree.heading("Start", text="Start Time")
        self.tree.heading("End", text="End Time")
        self.tree.heading("Duration", text="Duration (min)")
        self.tree.heading("Rate", text="Rate ($/min)")
        self.tree.heading("Total", text="Total ($)")

        self.tree.column("ID", width=40, anchor="center")
        self.tree.column("Start", width=150, anchor="center")
        self.tree.column("End", width=150, anchor="center")
        self.tree.column("Duration", width=100, anchor="center")
        self.tree.column("Rate", width=90, anchor="center")
        self.tree.column("Total", width=90, anchor="center")

        # Buttons
        btn_frame = tk.Frame(log_frame)
        btn_frame.pack(fill=tk.X, pady=5)

        tk.Button(btn_frame, text="➕ Add Call Manually", command=self.add_call_dialog, 
                  bg="#3498db", fg="white", font=("Arial", 9, "bold"), width=18).pack(side=tk.LEFT, padx=5)
        tk.Button(btn_frame, text="✏️ Edit Selected", command=self.edit_call_dialog, 
                  bg="#f39c12", fg="white", font=("Arial", 9, "bold"), width=15).pack(side=tk.LEFT, padx=5)
        tk.Button(btn_frame, text="🗑️ Delete Selected", command=self.delete_call, 
                  bg="#e74c3c", fg="white", font=("Arial", 9, "bold"), width=15).pack(side=tk.LEFT, padx=5)
        tk.Button(btn_frame, text="🗑️ Clear All", command=self.clear_all_calls, 
                  bg="#95a5a6", fg="white", font=("Arial", 9, "bold"), width=12).pack(side=tk.LEFT, padx=5)

        # ========== BOTTOM: Summary & Export ==========
        bottom_frame = tk.Frame(self.root, bg="#34495e", pady=10)
        bottom_frame.pack(fill=tk.X, padx=10, pady=(0, 10))

        # Summary
        summary_frame = tk.Frame(bottom_frame, bg="#34495e")
        summary_frame.pack(side=tk.LEFT, padx=20)

        tk.Label(summary_frame, text="Total Calls:", bg="#34495e", fg="white", 
                 font=("Arial", 10, "bold")).grid(row=0, column=0, sticky="e", padx=5)
        self.total_calls_var = tk.StringVar(value="0")
        tk.Label(summary_frame, textvariable=self.total_calls_var, bg="#34495e", fg="#3498db",
                 font=("Arial", 10, "bold")).grid(row=0, column=1, sticky="w")

        tk.Label(summary_frame, text="Total Minutes:", bg="#34495e", fg="white", 
                 font=("Arial", 10, "bold")).grid(row=1, column=0, sticky="e", padx=5)
        self.total_minutes_var = tk.StringVar(value="0.00")
        tk.Label(summary_frame, textvariable=self.total_minutes_var, bg="#34495e", fg="#3498db",
                 font=("Arial", 10, "bold")).grid(row=1, column=1, sticky="w")

        tk.Label(summary_frame, text="Total Earned:", bg="#34495e", fg="white", 
                 font=("Arial", 10, "bold")).grid(row=2, column=0, sticky="e", padx=5)
        self.total_earned_var = tk.StringVar(value="$0.00")
        tk.Label(summary_frame, textvariable=self.total_earned_var, bg="#34495e", fg="#27ae60",
                 font=("Arial", 10, "bold")).grid(row=2, column=1, sticky="w")

        # Export button
        tk.Button(bottom_frame, text="📥 Export to CSV", command=self.export_csv, 
                  bg="#16a085", fg="white", font=("Arial", 11, "bold"), width=18, height=2).pack(side=tk.RIGHT, padx=20)

    # ========== Timer Functions ==========
    def get_current_seconds(self):
        """Get current timer seconds"""
        if self.running and self.start_time:
            return (datetime.now() - self.start_time).total_seconds()
        return 0

    def get_current_earning(self):
        """Calculate current earning"""
        if self.running and self.active_rate is not None:
            rate = self.active_rate
        else:
            try:
                rate = Decimal(self.rate_var.get())
            except:
                rate = self.default_rate
        
        seconds = self.get_current_seconds()
        minutes = Decimal(seconds) / Decimal('60')
        return rate * minutes

    def start_timer(self):
        """Start the call timer"""
        if self.running:
            return
        
        # Reset display
        self.last_display_seconds = 0
        self.last_display_earning = Decimal('0.00')
        
        self.running = True
        self.start_time = datetime.now()
        
        # Lock the current rate for this call
        try:
            self.active_rate = Decimal(self.rate_var.get())
        except:
            self.active_rate = self.default_rate
        
        self.start_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)

    def stop_and_log(self):
        """Stop timer and log the call"""
        if not self.running:
            return
        
        self.running = False
        end_time = datetime.now()
        duration_seconds = (end_time - self.start_time).total_seconds()
        duration_min = Decimal(duration_seconds) / Decimal('60')

        rate = self.active_rate if self.active_rate is not None else self.default_rate
        total = (rate * duration_min).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

        # Add call
        call = {
            'id': self.next_id,
            'start': self.start_time,
            'end': end_time,
            'duration_min': duration_min.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            'rate': rate,
            'total': total
        }
        self.calls.append(call)
        self.next_id += 1

        # Reset timer
        self.start_time = None
        self.active_rate = None
        self.start_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.DISABLED)
        
        self.refresh_table()
        self.update_summary()

    # ========== Call Management ==========
    def add_call_dialog(self):
        """Dialog to manually add a call"""
        dialog = tk.Toplevel(self.root)
        dialog.title("Add Call Manually")
        dialog.geometry("400x300")
        dialog.resizable(False, False)
        dialog.grab_set()

        tk.Label(dialog, text="Start Time (YYYY-MM-DD HH:MM:SS):", font=("Arial", 9)).pack(pady=(20, 5))
        start_entry = tk.Entry(dialog, width=30, font=("Arial", 10))
        start_entry.insert(0, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        start_entry.pack()

        tk.Label(dialog, text="End Time (YYYY-MM-DD HH:MM:SS):", font=("Arial", 9)).pack(pady=(10, 5))
        end_entry = tk.Entry(dialog, width=30, font=("Arial", 10))
        end_entry.insert(0, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        end_entry.pack()

        tk.Label(dialog, text="Duration (minutes):", font=("Arial", 9)).pack(pady=(10, 5))
        duration_entry = tk.Entry(dialog, width=15, font=("Arial", 10))
        duration_entry.insert(0, "0.00")
        duration_entry.pack()

        tk.Label(dialog, text="Rate ($/min):", font=("Arial", 9)).pack(pady=(10, 5))
        rate_entry = tk.Entry(dialog, width=15, font=("Arial", 10))
        rate_entry.insert(0, str(self.default_rate))
        rate_entry.pack()

        def save_call():
            try:
                start_txt = start_entry.get().strip()
                end_txt = end_entry.get().strip()
                dur_txt = duration_entry.get().strip()
                rate = Decimal(rate_entry.get().strip())

                start = datetime.strptime(start_txt, "%Y-%m-%d %H:%M:%S") if start_txt else None
                end = datetime.strptime(end_txt, "%Y-%m-%d %H:%M:%S") if end_txt else None

                if dur_txt:
                    duration_min = Decimal(dur_txt)
                elif start and end:
                    if end < start:
                        raise ValueError("End time must be after start time.")
                    seconds = Decimal((end - start).total_seconds())
                    duration_min = (seconds / Decimal('60')).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                else:
                    raise ValueError("Provide either Duration or both Start and End times.")

                if duration_min < 0 or rate < 0:
                    raise ValueError("Values must be non-negative.")

                # If only duration provided, set end=now and backfill start
                if not (start and end):
                    end = datetime.now()
                    start = end - timedelta(minutes=float(duration_min))

                total = (rate * duration_min).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

                call = {
                    'id': self.next_id,
                    'start': start,
                    'end': end,
                    'duration_min': duration_min,
                    'rate': rate,
                    'total': total
                }
                self.calls.append(call)
                self.next_id += 1

                self.refresh_table()
                self.update_summary()
                dialog.destroy()
            except Exception as e:
                messagebox.showerror("Invalid Input", f"Error: {str(e)}", parent=dialog)

        btn_frame = tk.Frame(dialog)
        btn_frame.pack(pady=20)
        tk.Button(btn_frame, text="Save", command=save_call, bg="#27ae60", fg="white", 
                  font=("Arial", 10, "bold"), width=10).pack(side=tk.LEFT, padx=5)
        tk.Button(btn_frame, text="Cancel", command=dialog.destroy, bg="#95a5a6", fg="white",
                  font=("Arial", 10, "bold"), width=10).pack(side=tk.LEFT, padx=5)

    def edit_call_dialog(self):
        """Dialog to edit selected call"""
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("No Selection", "Please select a call to edit.")
            return

        item = self.tree.item(selection[0])
        call_id = int(item['values'][0])
        call = next((c for c in self.calls if c['id'] == call_id), None)
        
        if not call:
            return

        dialog = tk.Toplevel(self.root)
        dialog.title(f"Edit Call #{call_id}")
        dialog.geometry("400x300")
        dialog.resizable(False, False)
        dialog.grab_set()

        tk.Label(dialog, text="Start Time (YYYY-MM-DD HH:MM:SS):", font=("Arial", 9)).pack(pady=(20, 5))
        start_entry = tk.Entry(dialog, width=30, font=("Arial", 10))
        start_entry.insert(0, call['start'].strftime("%Y-%m-%d %H:%M:%S"))
        start_entry.pack()

        tk.Label(dialog, text="End Time (YYYY-MM-DD HH:MM:SS):", font=("Arial", 9)).pack(pady=(10, 5))
        end_entry = tk.Entry(dialog, width=30, font=("Arial", 10))
        end_entry.insert(0, call['end'].strftime("%Y-%m-%d %H:%M:%S"))
        end_entry.pack()

        tk.Label(dialog, text="Duration (minutes):", font=("Arial", 9)).pack(pady=(10, 5))
        duration_entry = tk.Entry(dialog, width=15, font=("Arial", 10))
        duration_entry.insert(0, str(call['duration_min']))
        duration_entry.pack()

        tk.Label(dialog, text="Rate ($/min):", font=("Arial", 9)).pack(pady=(10, 5))
        rate_entry = tk.Entry(dialog, width=15, font=("Arial", 10))
        rate_entry.insert(0, str(call['rate']))
        rate_entry.pack()

        def save_changes():
            try:
                call['start'] = datetime.strptime(start_entry.get().strip(), "%Y-%m-%d %H:%M:%S")
                call['end'] = datetime.strptime(end_entry.get().strip(), "%Y-%m-%d %H:%M:%S")
                call['duration_min'] = Decimal(duration_entry.get().strip())
                call['rate'] = Decimal(rate_entry.get().strip())
                
                if call['duration_min'] < 0 or call['rate'] < 0:
                    raise ValueError("Values must be non-negative")
                
                call['total'] = (call['rate'] * call['duration_min']).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                
                self.refresh_table()
                self.update_summary()
                dialog.destroy()
            except Exception as e:
                messagebox.showerror("Invalid Input", f"Error: {str(e)}", parent=dialog)

        btn_frame = tk.Frame(dialog)
        btn_frame.pack(pady=20)
        tk.Button(btn_frame, text="Save", command=save_changes, bg="#27ae60", fg="white",
                  font=("Arial", 10, "bold"), width=10).pack(side=tk.LEFT, padx=5)
        tk.Button(btn_frame, text="Cancel", command=dialog.destroy, bg="#95a5a6", fg="white",
                  font=("Arial", 10, "bold"), width=10).pack(side=tk.LEFT, padx=5)

    def delete_call(self):
        """Delete selected call"""
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("No Selection", "Please select a call to delete.")
            return

        if not messagebox.askyesno("Confirm Delete", "Are you sure you want to delete this call?"):
            return

        item = self.tree.item(selection[0])
        call_id = int(item['values'][0])
        self.calls = [c for c in self.calls if c['id'] != call_id]
        
        self.refresh_table()
        self.update_summary()

    def clear_all_calls(self):
        """Clear all calls"""
        if not self.calls:
            messagebox.showinfo("No Calls", "Call log is already empty.")
            return

        if not messagebox.askyesno("Confirm Clear All", "Are you sure you want to delete ALL calls?"):
            return

        self.calls = []
        self.next_id = 1
        self.refresh_table()
        self.update_summary()

    # ========== Table & Display Updates ==========
    def refresh_table(self):
        """Refresh the call log table"""
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        for call in self.calls:
            self.tree.insert("", tk.END, values=(
                call['id'],
                call['start'].strftime("%Y-%m-%d %H:%M:%S"),
                call['end'].strftime("%Y-%m-%d %H:%M:%S"),
                f"{call['duration_min']:.2f}",
                f"${call['rate']:.2f}",
                f"${call['total']:.2f}"
            ))

    def update_summary(self):
        """Update summary statistics"""
        total_calls = len(self.calls)
        total_minutes = sum(c['duration_min'] for c in self.calls)
        total_earned = sum(c['total'] for c in self.calls)

        self.total_calls_var.set(str(total_calls))
        self.total_minutes_var.set(f"{total_minutes:.2f}")
        self.total_earned_var.set(money(total_earned))

    def export_csv(self):
        """Export calls to CSV"""
        if not self.calls:
            messagebox.showinfo("No Data", "No calls to export. Add some calls first.")
            return

        path = filedialog.asksaveasfilename(
            title="Export CSV",
            defaultextension=".csv",
            filetypes=[("CSV Files", "*.csv"), ("All Files", "*.*")],
            initialfile=f"opi_calls_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        )
        
        if not path:
            return

        try:
            with open(path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(["OPI Billing Timer Export"])
                writer.writerow(["Exported:", datetime.now().strftime('%Y-%m-%d %H:%M:%S')])
                writer.writerow([])
                writer.writerow(["Call #", "Start Time", "End Time", "Duration (min)", "Rate ($/min)", "Total ($)"])
                
                for call in self.calls:
                    writer.writerow([
                        call['id'],
                        call['start'].strftime('%Y-%m-%d %H:%M:%S'),
                        call['end'].strftime('%Y-%m-%d %H:%M:%S'),
                        f"{call['duration_min']:.2f}",
                        f"{call['rate']:.2f}",
                        f"{call['total']:.2f}"
                    ])
                
                writer.writerow([])
                total_calls = len(self.calls)
                total_minutes = sum(c['duration_min'] for c in self.calls)
                total_earned = sum(c['total'] for c in self.calls)
                writer.writerow(["TOTALS", "", "", f"{total_minutes:.2f}", "", f"{total_earned:.2f}"])
                writer.writerow(["Total Calls:", total_calls])
            
            messagebox.showinfo("Export Successful", f"Saved to:\n{path}")
        except Exception as e:
            messagebox.showerror("Export Failed", f"Error: {str(e)}")

    def _tick(self):
        """Update timer display every second"""
        if self.running:
            seconds = self.get_current_seconds()
            earning = self.get_current_earning()
            self.last_display_seconds = int(seconds)
            self.last_display_earning = earning
        
        self.timer_var.set(format_time(self.last_display_seconds))
        self.earning_var.set(money(self.last_display_earning))
        
        self.tick_job = self.root.after(1000, self._tick)


if __name__ == "__main__":
    root = tk.Tk()
    app = OPIBillingTimer(root)
    root.mainloop()