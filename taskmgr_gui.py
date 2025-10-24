import tkinter as tk
from tkinter import ttk, messagebox
import psutil
import platform
import threading
import time
from datetime import datetime


class TaskManagerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Task Manager")
        self.root.geometry("1200x700")
        
        self.sort_column = "mem_mb"
        self.sort_reverse = True
        self.auto_refresh = True
        self.refresh_interval = 2000
        self.selected_pid = None
        self._refresh_lock = threading.Lock()
        
        self.create_menu()
        self.create_notebook()
        self.create_processes_tab()
        self.create_performance_tab()
        self.create_status_bar()
        
        self.refresh_data()
        
    def create_menu(self):
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)
        

        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="File", menu=file_menu)
        file_menu.add_command(label="Run new task", command=self.run_new_task)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.root.quit)
        

        options_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Options", menu=options_menu)
        options_menu.add_checkbutton(label="Always on top", command=self.toggle_always_on_top)
        options_menu.add_separator()
        options_menu.add_command(label="Refresh now", command=self.manual_refresh)
        

        view_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="View", menu=view_menu)
        view_menu.add_command(label="Refresh speed: Normal (2s)", command=lambda: self.set_refresh_interval(2000))
        view_menu.add_command(label="Refresh speed: Fast (1s)", command=lambda: self.set_refresh_interval(1000))
        view_menu.add_command(label="Refresh speed: Slow (4s)", command=lambda: self.set_refresh_interval(4000))
        
    def create_notebook(self):
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
    def create_processes_tab(self):
        processes_frame = ttk.Frame(self.notebook)
        self.notebook.add(processes_frame, text="Processes")
        

        button_frame = ttk.Frame(processes_frame)
        button_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Button(button_frame, text="End Task", command=self.end_task).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Refresh", command=self.manual_refresh).pack(side=tk.LEFT, padx=5)
        

        search_frame = ttk.Frame(processes_frame)
        search_frame.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(search_frame, text="Filter:").pack(side=tk.LEFT, padx=5)
        self.filter_var = tk.StringVar()
        self.filter_var.trace('w', lambda *args: self.apply_filter())
        ttk.Entry(search_frame, textvariable=self.filter_var, width=30).pack(side=tk.LEFT, padx=5)
        

        tree_frame = ttk.Frame(processes_frame)
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        

        vsb = ttk.Scrollbar(tree_frame, orient="vertical")
        hsb = ttk.Scrollbar(tree_frame, orient="horizontal")
        

        columns = ("name", "pid", "user", "cpu", "memory", "threads", "disk_read", "disk_write", "status")
        self.process_tree = ttk.Treeview(tree_frame, columns=columns, show="headings",
                                         yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        
        vsb.config(command=self.process_tree.yview)
        hsb.config(command=self.process_tree.xview)
        

        self.process_tree.heading("name", text="Name", command=lambda: self.sort_treeview("name"))
        self.process_tree.heading("pid", text="PID", command=lambda: self.sort_treeview("pid"))
        self.process_tree.heading("user", text="User", command=lambda: self.sort_treeview("user"))
        self.process_tree.heading("cpu", text="CPU %", command=lambda: self.sort_treeview("cpu_percent"))
        self.process_tree.heading("memory", text="Memory (MB)", command=lambda: self.sort_treeview("mem_mb"))
        self.process_tree.heading("threads", text="Threads", command=lambda: self.sort_treeview("threads"))
        self.process_tree.heading("disk_read", text="Disk Read (MB)", command=lambda: self.sort_treeview("disk_read_mb"))
        self.process_tree.heading("disk_write", text="Disk Write (MB)", command=lambda: self.sort_treeview("disk_write_mb"))
        self.process_tree.heading("status", text="Status", command=lambda: self.sort_treeview("status"))
        

        self.process_tree.column("name", width=200)
        self.process_tree.column("pid", width=80)
        self.process_tree.column("user", width=120)
        self.process_tree.column("cpu", width=80)
        self.process_tree.column("memory", width=120)
        self.process_tree.column("threads", width=80)
        self.process_tree.column("disk_read", width=120)
        self.process_tree.column("disk_write", width=120)
        self.process_tree.column("status", width=100)
        

        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        hsb.pack(side=tk.BOTTOM, fill=tk.X)
        self.process_tree.pack(fill=tk.BOTH, expand=True)
        

        self.process_tree.bind('<<TreeviewSelect>>', self.on_select)
        

        self.process_data = []
        
    def create_performance_tab(self):

        perf_frame = ttk.Frame(self.notebook)
        self.notebook.add(perf_frame, text="Performance")
        

        stats_frame = ttk.LabelFrame(perf_frame, text="System Statistics", padding=20)
        stats_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        

        cpu_frame = ttk.Frame(stats_frame)
        cpu_frame.pack(fill=tk.X, pady=10)
        ttk.Label(cpu_frame, text="CPU Usage:", font=('Arial', 12, 'bold')).pack(side=tk.LEFT)
        self.cpu_label = ttk.Label(cpu_frame, text="0.0%", font=('Arial', 12))
        self.cpu_label.pack(side=tk.LEFT, padx=10)
        

        mem_frame = ttk.Frame(stats_frame)
        mem_frame.pack(fill=tk.X, pady=10)
        ttk.Label(mem_frame, text="Memory:", font=('Arial', 12, 'bold')).pack(side=tk.LEFT)
        self.mem_label = ttk.Label(mem_frame, text="0.0 GB / 0.0 GB (0.0%)", font=('Arial', 12))
        self.mem_label.pack(side=tk.LEFT, padx=10)
        

        disk_frame = ttk.Frame(stats_frame)
        disk_frame.pack(fill=tk.X, pady=10)
        ttk.Label(disk_frame, text="Disk:", font=('Arial', 12, 'bold')).pack(side=tk.LEFT)
        self.disk_label = ttk.Label(disk_frame, text="0.0 GB / 0.0 GB (0.0%)", font=('Arial', 12))
        self.disk_label.pack(side=tk.LEFT, padx=10)
        

        net_frame = ttk.Frame(stats_frame)
        net_frame.pack(fill=tk.X, pady=10)
        ttk.Label(net_frame, text="Network:", font=('Arial', 12, 'bold')).pack(side=tk.LEFT)
        self.net_label = ttk.Label(net_frame, text="Sent: 0.0 MB | Recv: 0.0 MB", font=('Arial', 12))
        self.net_label.pack(side=tk.LEFT, padx=10)
        

        proc_frame = ttk.Frame(stats_frame)
        proc_frame.pack(fill=tk.X, pady=10)
        ttk.Label(proc_frame, text="Processes:", font=('Arial', 12, 'bold')).pack(side=tk.LEFT)
        self.proc_count_label = ttk.Label(proc_frame, text="0", font=('Arial', 12))
        self.proc_count_label.pack(side=tk.LEFT, padx=10)
        

        thread_frame = ttk.Frame(stats_frame)
        thread_frame.pack(fill=tk.X, pady=10)
        ttk.Label(thread_frame, text="Threads:", font=('Arial', 12, 'bold')).pack(side=tk.LEFT)
        self.thread_count_label = ttk.Label(thread_frame, text="0", font=('Arial', 12))
        self.thread_count_label.pack(side=tk.LEFT, padx=10)
        
    def create_status_bar(self):
        self.status_bar = ttk.Label(self.root, text="Ready", relief=tk.SUNKEN, anchor=tk.W)
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)
        
    def get_process_info(self, proc):
        try:
            with proc.oneshot():
                pid = proc.pid
                name = proc.name()
                
                try:
                    username = proc.username()
                except (psutil.AccessDenied, AttributeError):
                    username = 'N/A'
                
                try:
                    cpu_percent = proc.cpu_percent(interval=0)
                except (psutil.AccessDenied, AttributeError):
                    cpu_percent = 0.0
                
                try:
                    mem_info = proc.memory_info()
                    mem_mb = mem_info.rss / (1024 * 1024)
                except (psutil.AccessDenied, AttributeError):
                    mem_mb = 0.0
                
                try:
                    num_threads = proc.num_threads()
                except (psutil.AccessDenied, AttributeError):
                    num_threads = 0
                
                try:
                    io_counters = proc.io_counters()
                    disk_read_mb = io_counters.read_bytes / (1024 * 1024)
                    disk_write_mb = io_counters.write_bytes / (1024 * 1024)
                except (psutil.AccessDenied, AttributeError):
                    disk_read_mb = 0.0
                    disk_write_mb = 0.0
                
                try:
                    status = proc.status()
                except (psutil.AccessDenied, AttributeError):
                    status = 'unknown'
                
                return {
                    'name': name,
                    'pid': pid,
                    'user': username,
                    'cpu_percent': cpu_percent,
                    'mem_mb': mem_mb,
                    'threads': num_threads,
                    'disk_read_mb': disk_read_mb,
                    'disk_write_mb': disk_write_mb,
                    'status': status,
                }
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            return None
    
    def get_system_stats(self):
        """Get system-wide statistics"""
        cpu_percent = psutil.cpu_percent(interval=0.1)
        mem = psutil.virtual_memory()
        disk = psutil.disk_usage('/')
        net = psutil.net_io_counters()
        
        return {
            'cpu_percent': cpu_percent,
            'mem_total': mem.total / (1024**3),
            'mem_used': mem.used / (1024**3),
            'mem_percent': mem.percent,
            'disk_total': disk.total / (1024**3),
            'disk_used': disk.used / (1024**3),
            'disk_percent': disk.percent,
            'net_sent': net.bytes_sent / (1024**2),
            'net_recv': net.bytes_recv / (1024**2),
        }
    
    def collect_processes(self):
        attrs = [
            "pid",
            "name",
            "username",
            "cpu_percent",
            "memory_info",
            "num_threads",
            "io_counters",
            "status",
        ]
        processes = []
        for proc in psutil.process_iter(attrs=attrs, ad_value=None):
            info = proc.info
            mem_info = info.get("memory_info")
            io_counters = info.get("io_counters")
            processes.append({
                "name": info.get("name") or "Unknown",
                "pid": info.get("pid"),
                "user": info.get("username") or "N/A",
                "cpu_percent": info.get("cpu_percent") or 0.0,
                "mem_mb": (mem_info.rss / (1024 * 1024)) if mem_info else 0.0,
                "threads": info.get("num_threads") or 0,
                "disk_read_mb": (io_counters.read_bytes / (1024 * 1024)) if io_counters else 0.0,
                "disk_write_mb": (io_counters.write_bytes / (1024 * 1024)) if io_counters else 0.0,
                "status": info.get("status") or "unknown",
            })
        return processes
    
    def update_process_list(self):
        for item in self.process_tree.get_children():
            self.process_tree.delete(item)
        
        filter_text = self.filter_var.get().lower()
        filtered_data = self.process_data
        if filter_text:
            filtered_data = [p for p in self.process_data if filter_text in p['name'].lower()]
        
        if self.sort_column:
            reverse = self.sort_reverse
            if self.sort_column in ['pid', 'cpu_percent', 'mem_mb', 'threads', 'disk_read_mb', 'disk_write_mb']:
                filtered_data.sort(key=lambda x: x.get(self.sort_column, 0), reverse=reverse)
            else:
                filtered_data.sort(key=lambda x: str(x.get(self.sort_column, '')).lower(), reverse=reverse)
        for proc in filtered_data:
            values = (
                proc['name'],
                proc['pid'],
                proc['user'],
                f"{proc['cpu_percent']:.1f}",
                f"{proc['mem_mb']:.2f}",
                proc['threads'],
                f"{proc['disk_read_mb']:.2f}",
                f"{proc['disk_write_mb']:.2f}",
                proc['status']
            )
            self.process_tree.insert('', tk.END, values=values, tags=(proc['pid'],))
        
        self.status_bar.config(text=f"Processes: {len(filtered_data)} | Last updated: {datetime.now().strftime('%H:%M:%S')}")
    
    def update_performance_stats(self):
        try:
            stats = self.get_system_stats()
            
            self.cpu_label.config(text=f"{stats['cpu_percent']:.1f}%")
            self.mem_label.config(text=f"{stats['mem_used']:.2f} GB / {stats['mem_total']:.2f} GB ({stats['mem_percent']:.1f}%)")
            self.disk_label.config(text=f"{stats['disk_used']:.2f} GB / {stats['disk_total']:.2f} GB ({stats['disk_percent']:.1f}%)")
            self.net_label.config(text=f"Sent: {stats['net_sent']:.2f} MB | Recv: {stats['net_recv']:.2f} MB")
            

            proc_count = len(self.process_data)
            thread_count = sum(p['threads'] for p in self.process_data)
            
            self.proc_count_label.config(text=str(proc_count))
            self.thread_count_label.config(text=str(thread_count))
        except Exception as e:
            print(f"Error updating performance stats: {e}")
    
    def refresh_data(self, force=False):
        if not self.auto_refresh and not force:
            return
        
        def schedule_next():
            if self.auto_refresh:
                self.root.after(self.refresh_interval, self.refresh_data)
        
        if not self._refresh_lock.acquire(blocking=False):
            schedule_next()
            return
        
        def background_update():
            try:

                self.process_data = self.collect_processes()
                

                self.root.after(0, self.update_process_list)
                self.root.after(0, self.update_performance_stats)
            except Exception as e:
                print(f"Error in background update: {e}")
            finally:
                self._refresh_lock.release()
        

        thread = threading.Thread(target=background_update, daemon=True)
        thread.start()
        
        schedule_next()
    
    def manual_refresh(self):
        """Manual refresh triggered by user"""
        self.status_bar.config(text="Refreshing...")
        self.refresh_data(force=True)
    
    def apply_filter(self):
        """Apply filter to process list"""
        self.update_process_list()
    
    def sort_treeview(self, column):
        """Sort treeview by column"""
        if self.sort_column == column:
            self.sort_reverse = not self.sort_reverse
        else:
            self.sort_column = column
            self.sort_reverse = True
        self.update_process_list()
    
    def on_select(self, event):
        """Handle selection in treeview"""
        selection = self.process_tree.selection()
        if selection:
            item = self.process_tree.item(selection[0])
            self.selected_pid = item['values'][1] if len(item['values']) > 1 else None
    
    def end_task(self):
        if not self.selected_pid:
            messagebox.showwarning("No Selection", "Please select a process to end.")
            return
        
        result = messagebox.askyesno("End Task", 
                                     f"Do you want to end process with PID {self.selected_pid}?\n\n"
                                     "This may cause data loss if the program has unsaved data.")
        
        if result:
            try:
                proc = psutil.Process(self.selected_pid)
                proc_name = proc.name()
                proc.terminate()
                proc.wait(timeout=3)
                messagebox.showinfo("Success", f"Process '{proc_name}' (PID: {self.selected_pid}) has been terminated.")
                self.manual_refresh()
            except psutil.NoSuchProcess:
                messagebox.showerror("Error", f"Process {self.selected_pid} not found.")
            except psutil.AccessDenied:
                messagebox.showerror("Error", f"Access denied. Cannot terminate process {self.selected_pid}.\n\n"
                                              "Try running as administrator.")
            except psutil.TimeoutExpired:
                try:
                    proc.kill()
                    messagebox.showinfo("Success", f"Process {self.selected_pid} was forcefully killed.")
                    self.manual_refresh()
                except Exception as e:
                    messagebox.showerror("Error", f"Failed to kill process: {e}")
            except Exception as e:
                messagebox.showerror("Error", f"Error terminating process: {e}")
    
    def run_new_task(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Create New Task")
        dialog.geometry("400x120")
        dialog.transient(self.root)
        dialog.grab_set()
        
        ttk.Label(dialog, text="Enter the name of a program, folder, document, or Internet resource:").pack(pady=10, padx=10)
        
        entry = ttk.Entry(dialog, width=50)
        entry.pack(pady=5, padx=10)
        entry.focus()
        
        def run_command():
            command = entry.get().strip()
            if command:
                try:
                    import subprocess
                    subprocess.Popen(command, shell=True)
                    dialog.destroy()
                except Exception as e:
                    messagebox.showerror("Error", f"Failed to run command: {e}")
        
        button_frame = ttk.Frame(dialog)
        button_frame.pack(pady=10)
        ttk.Button(button_frame, text="OK", command=run_command).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Cancel", command=dialog.destroy).pack(side=tk.LEFT, padx=5)
        
        entry.bind('<Return>', lambda e: run_command())
    
    def toggle_always_on_top(self):
        current = self.root.attributes('-topmost')
        self.root.attributes('-topmost', not current)
    
    def set_refresh_interval(self, interval):
        self.refresh_interval = interval
        messagebox.showinfo("Refresh Interval", f"Refresh interval set to {interval/1000} seconds.")


def main():
    root = tk.Tk()
    app = TaskManagerGUI(root)
    root.mainloop()


if __name__ == '__main__':
    main()
