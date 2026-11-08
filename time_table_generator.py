import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk, filedialog
import random
from datetime import datetime
import os
import json
import sys
from pathlib import Path
import webbrowser


class Timetable:
    def __init__(self, root):
        self.root = root
        self.root.title("🎓 Advanced School Timetable Generator")
        self.root.geometry("1000x750")
        self.root.configure(bg="#2c3e50")

        # Center the window
        self.center_window(1000, 750)
        self.root.minsize(900, 650)

        # Enhanced color palette
        self.colors = {
            "primary": "#3498db",
            "secondary": "#2ecc71",
            "danger": "#e74c3c",
            "warning": "#f39c12",
            "dark": "#2c3e50",
            "light": "#ecf0f1",
            "accent": "#9b59b6",
            "info": "#1abc9c",
            "success": "#27ae60",
            "common": "#e67e22",
            "double_period": "#d35400",
            "science": "#3498db",
            "arts": "#9b59b6",
            "commerce": "#1abc9c",
            "general": "#7f8c8d",
        }

        # Initialize all required variables
        self.schedule = {}
        self.common_subjects = []
        self.department_specific = {}
        self.dates_list = []
        self.subject_pool = {}
        self.used_subjects_per_day = {}
        self.double_period_assignments = {}
        self.subject_weights = {}
        self.double_period_preferences = {}

        # Create widgets
        self.create_widgets()

        # Footer
        self.footer_label = tk.Label(
            root,
            text=f"© 2026 Advanced Timetable Generator | Double Period Support | {datetime.now().strftime('%Y-%m-%d')}",
            font=("Arial", 8),
            bg="#34495e",
            fg=self.colors["light"],
        )
        self.footer_label.pack(side=tk.BOTTOM, fill=tk.X, pady=5)

        # Initialize settings display
        self.update_settings_display()

    def center_window(self, width, height):
        """Center the window on the screen"""
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        x = (screen_width - width) // 2
        y = (screen_height - height) // 2
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    def create_widgets(self):
        # Header Frame
        header_frame = tk.Frame(self.root, bg=self.colors["dark"], height=140)
        header_frame.pack(fill=tk.X, pady=(0, 10))

        # Decorative bar
        deco_frame = tk.Frame(header_frame, bg=self.colors["double_period"], height=5)
        deco_frame.pack(fill=tk.X, side=tk.TOP)

        # Main title
        title_label = tk.Label(
            header_frame,
            text="🏫 ADVANCED TIMETABLE GENERATOR",
            font=("Helvetica", 24, "bold"),
            bg=self.colors["dark"],
            fg=self.colors["light"],
        )
        title_label.pack(pady=10)

        subtitle_label = tk.Label(
            header_frame,
            text="With Double Periods & Smart Subject Scheduling",
            font=("Arial", 12, "italic"),
            bg=self.colors["dark"],
            fg=self.colors["double_period"],
        )
        subtitle_label.pack(pady=(0, 5))

        # Features label
        features_text = "🔄 Daily Variation | 🔗 Common Subjects | ⏰ Double Periods | 🎯 Weighted Scheduling"
        features_label = tk.Label(
            header_frame,
            text=features_text,
            font=("Arial", 10, "bold"),
            bg=self.colors["dark"],
            fg=self.colors["info"],
        )
        features_label.pack(pady=(0, 10))

        # Main content frame with scrollbar
        main_frame = tk.Frame(self.root, bg=self.colors["dark"])
        main_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        # Create a canvas and scrollbar
        canvas = tk.Canvas(main_frame, bg=self.colors["dark"], highlightthickness=0)
        scrollbar = ttk.Scrollbar(main_frame, orient="vertical", command=canvas.yview)
        self.button_frame = tk.Frame(canvas, bg=self.colors["dark"])

        self.button_frame.bind(
            "<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        canvas.create_window((0, 0), window=self.button_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Bind mouse wheel for scrolling
        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        canvas.bind_all("<MouseWheel>", _on_mousewheel)

        # Create buttons - organized in 4 columns
        buttons = [
            (
                "🎲 Generate Timetable",
                self.time_table_scheduling,
                self.colors["primary"],
                "#2980b9",
            ),
            (
                "🔗 Set Common Subjects",
                self.set_common_subjects,
                self.colors["common"],
                "#d35400",
            ),
            (
                "⏰ Set Double Periods",
                self.set_double_period_preferences,
                self.colors["double_period"],
                "#a04000",
            ),
            (
                "⚖️ Set Subject Weights",
                self.set_subject_weights,
                self.colors["accent"],
                "#8e44ad",
            ),
            (
                "👁️ View Timetable",
                self.view_timetable,
                self.colors["secondary"],
                "#27ae60",
            ),
            ("📊 Statistics", self.show_stats, self.colors["info"], "#16a085"),
            (
                "📈 Load/Save Config",
                self.config_manager,
                self.colors["warning"],
                "#d35400",
            ),
            (
                "🔄 Check Variation",
                self.check_daily_variation,
                self.colors["accent"],
                "#8e44ad",
            ),
            (
                "📄 Save All Files",
                self.save_all_timetables,
                self.colors["success"],
                "#27ae60",
            ),
            (
                "🖨 Print Timetable",
                self.print_timetable,
                self.colors["warning"],
                "#d35400",
            ),
            ("🗑️ Clear All", self.clear_timetable, self.colors["danger"], "#c0392b"),
            ("🚪 Exit", self.root.quit, self.colors["dark"], "#34495e"),
        ]

        # Create 4 columns for better layout
        for i, (text, command, color, hover_color) in enumerate(buttons):
            row = i // 4
            col = i % 4
            btn = tk.Button(
                self.button_frame,
                text=text,
                command=command,
                font=("Arial", 10, "bold"),
                bg=color,
                fg="white",
                padx=15,
                pady=12,
                relief=tk.RAISED,
                borderwidth=2,
                cursor="hand2",
                activebackground=hover_color,
                activeforeground="white",
                width=20,
            )
            btn.grid(row=row, column=col, padx=5, pady=5, sticky="ew")
            self.button_frame.grid_columnconfigure(col, weight=1)

            # Hover effect
            btn.bind("<Enter>", lambda e, b=btn, h=hover_color: b.config(bg=h))
            btn.bind("<Leave>", lambda e, b=btn, c=color: b.config(bg=c))

        # Status bar
        self.status_var = tk.StringVar(
            value="✅ Ready - Configure subjects and double periods first!"
        )
        status_bar = tk.Label(
            self.root,
            textvariable=self.status_var,
            font=("Arial", 9),
            bg="#34495e",
            fg=self.colors["light"],
            relief=tk.SUNKEN,
            anchor=tk.W,
            padx=10,
        )
        status_bar.pack(side=tk.BOTTOM, fill=tk.X, pady=(10, 0))

        # Settings display
        self.settings_frame = tk.Frame(
            self.root, bg="#34495e", relief=tk.RIDGE, borderwidth=2
        )
        self.settings_frame.pack(fill=tk.X, padx=20, pady=10)

        self.settings_label = tk.Label(
            self.settings_frame,
            text="ℹ️ No configuration set yet",
            font=("Arial", 9),
            bg="#34495e",
            fg=self.colors["light"],
            pady=5,
        )
        self.settings_label.pack()

    def set_common_subjects(self):
        """Set common subjects for all departments"""
        dialog = tk.Toplevel(self.root)
        dialog.title("🔗 Set Common Subjects")
        dialog.configure(bg=self.colors["light"])
        dialog.geometry("600x550")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()

        # Center the dialog
        self.center_dialog(dialog)

        # Header
        header = tk.Frame(dialog, bg=self.colors["common"], height=60)
        header.pack(fill=tk.X)

        tk.Label(
            header,
            text="🔗 COMMON SUBJECTS CONFIGURATION",
            font=("Arial", 16, "bold"),
            bg=self.colors["common"],
            fg="white",
        ).pack(pady=15)

        # Content
        content = tk.Frame(dialog, bg=self.colors["light"], padx=30, pady=20)
        content.pack(fill=tk.BOTH, expand=True)

        explanation = """Common subjects are taught to ALL departments at the same time.

Examples:
• English Language
• Mathematics
• Physical Education
• Moral Education
• Assembly/Fellowship

Enter subjects (one per line or comma separated):"""

        tk.Label(
            content,
            text=explanation,
            font=("Arial", 10),
            bg=self.colors["light"],
            fg=self.colors["dark"],
            wraplength=500,
            justify=tk.LEFT,
        ).pack(pady=(0, 15))

        # Text widget for subject input
        text_frame = tk.Frame(content, bg=self.colors["light"])
        text_frame.pack(fill=tk.BOTH, expand=True, pady=10)

        common_subjects_text = tk.Text(
            text_frame,
            height=8,
            width=50,
            font=("Arial", 10),
            wrap=tk.WORD,
            bg="white",
            fg=self.colors["dark"],
            relief=tk.SOLID,
            borderwidth=1,
        )
        common_subjects_text.pack(fill=tk.BOTH, expand=True, pady=5)

        # Load existing common subjects if any
        if self.common_subjects:
            common_subjects_text.insert(1.0, "\n".join(self.common_subjects))

        # Suggestions frame
        suggestions_frame = tk.Frame(content, bg=self.colors["light"])
        suggestions_frame.pack(fill=tk.X, pady=(10, 0))

        tk.Label(
            suggestions_frame,
            text="Suggested common subjects:",
            font=("Arial", 9, "bold"),
            bg=self.colors["light"],
            fg=self.colors["dark"],
        ).pack(anchor=tk.W)

        suggestions = "English, Mathematics, Physical Education, Moral Education, Assembly, Library, Fellowship"
        tk.Label(
            suggestions_frame,
            text=suggestions,
            font=("Arial", 9, "italic"),
            bg=self.colors["light"],
            fg="#7f8c8d",
        ).pack(anchor=tk.W)

        def save_common_subjects():
            text_content = common_subjects_text.get(1.0, tk.END).strip()

            if not text_content:
                messagebox.showwarning("Warning", "Please enter at least one subject!")
                return

            # Parse subjects - handle both comma separated and newline separated
            subjects = []
            lines = text_content.split("\n")
            for line in lines:
                line = line.strip()
                if not line:
                    continue
                if "," in line:
                    subjects.extend([s.strip() for s in line.split(",") if s.strip()])
                else:
                    subjects.append(line)

            if not subjects:
                messagebox.showwarning("Warning", "No valid subjects entered!")
                return

            self.common_subjects = subjects
            self.update_settings_display()
            self.status_var.set(f"✅ {len(subjects)} common subjects set")
            dialog.destroy()
            messagebox.showinfo(
                "Success",
                f"Common subjects saved successfully!\n\n"
                f"Total subjects: {len(subjects)}\n"
                f"Subjects: {', '.join(subjects[:5])}"
                f"{'...' if len(subjects) > 5 else ''}",
            )

        # Buttons
        btn_frame = tk.Frame(content, bg=self.colors["light"])
        btn_frame.pack(pady=20)

        save_btn = tk.Button(
            btn_frame,
            text="💾 Save Subjects (Enter)",
            command=save_common_subjects,
            bg=self.colors["success"],
            fg="white",
            font=("Arial", 10, "bold"),
            padx=20,
            pady=8,
            cursor="hand2",
        )
        save_btn.pack(side=tk.LEFT, padx=5)

        cancel_btn = tk.Button(
            btn_frame,
            text="❌ Cancel (Esc)",
            command=dialog.destroy,
            bg=self.colors["danger"],
            fg="white",
            font=("Arial", 10),
            padx=20,
            pady=8,
            cursor="hand2",
        )
        cancel_btn.pack(side=tk.LEFT, padx=5)

        # Bind Enter key to save
        dialog.bind("<Return>", lambda e: save_common_subjects())
        dialog.bind("<Escape>", lambda e: dialog.destroy())

        # Bind Ctrl+Enter and Ctrl+S to save
        dialog.bind("<Control-Return>", lambda e: save_common_subjects())
        dialog.bind("<Control-s>", lambda e: save_common_subjects())
        dialog.bind("<Control-S>", lambda e: save_common_subjects())

        # Make the save button default (highlighted)
        save_btn.focus_set()

        # Add help text
        help_label = tk.Label(
            content,
            text="💡 Tip: Press Enter to save, Esc to cancel",
            font=("Arial", 9, "italic"),
            bg=self.colors["light"],
            fg="#7f8c8d",
        )
        help_label.pack(pady=(5, 0))

    def center_dialog(self, dialog):
        """Center a dialog window on the screen"""
        dialog.update_idletasks()
        width = dialog.winfo_width()
        height = dialog.winfo_height()
        x = (dialog.winfo_screenwidth() // 2) - (width // 2)
        y = (dialog.winfo_screenheight() // 2) - (height // 2)
        dialog.geometry(f"{width}x{height}+{x}+{y}")

    def update_settings_display(self):
        """Update the settings display panel"""
        common_text = (
            f"🔗 Common Subjects: {len(self.common_subjects)} | "
            if self.common_subjects
            else ""
        )

        dept_text = ""
        if self.department_specific:
            dept_text = "📚 Departments: "
            for dept, subjects in self.department_specific.items():
                dept_text += f"{dept}({len(subjects)}) "

        double_text = ""
        if self.double_period_preferences:
            enabled = len(self.double_period_preferences.get("enabled", []))
            max_per_day = self.double_period_preferences.get("max_per_day", 0)
            double_text = (
                f" | ⏰ Double Periods: {enabled} subjects, max {max_per_day}/day"
            )

        weight_text = ""
        if self.subject_weights:
            weight_text = f" | ⚖️ Weighted subjects: {len(self.subject_weights)}"

        self.settings_label.config(
            text=f"ℹ️ {common_text}{dept_text}{double_text}{weight_text}"
        )

    def configure_day_schedules(self, dates_list):
        """Collect explicit period and break times for each selected day."""
        dialog = tk.Toplevel(self.root)
        dialog.title("⏰ Set Times for Each Day")
        dialog.configure(bg=self.colors["light"])
        dialog.geometry("800x650")
        dialog.transient(self.root)
        dialog.grab_set()
        self.center_dialog(dialog)

        tk.Label(
            dialog,
            text="Enter a start and end time for every period and break on each day.",
            font=("Arial", 11, "bold"),
            bg=self.colors["light"],
            fg=self.colors["dark"],
            wraplength=740,
        ).pack(padx=20, pady=15)
        tk.Label(
            dialog,
            text=(
                "Use 24-hour HH:MM format and add entries in daily order. "
                "Times are not pre-filled; entries must not overlap."
            ),
            font=("Arial", 9),
            bg=self.colors["light"],
            fg=self.colors["dark"],
        ).pack(pady=(0, 10))

        notebook = ttk.Notebook(dialog)
        notebook.pack(fill=tk.BOTH, expand=True, padx=15, pady=5)
        day_rows = {}

        for day in dates_list:
            page = tk.Frame(notebook, bg=self.colors["light"], padx=12, pady=12)
            notebook.add(page, text=day)
            rows_frame = tk.Frame(page, bg=self.colors["light"])
            rows_frame.pack(fill=tk.BOTH, expand=True, anchor=tk.N)
            day_rows[day] = []
            period_number = [0]

            def add_row(
                row_type,
                day_name=day,
                parent=rows_frame,
                counter=period_number,
            ):
                row = tk.Frame(parent, bg=self.colors["light"])
                row.pack(fill=tk.X, pady=3)
                if row_type == "period":
                    counter[0] += 1
                    ordinal = counter[0]
                    suffix = "th"
                    if ordinal % 100 not in (11, 12, 13):
                        suffix = {1: "st", 2: "nd", 3: "rd"}.get(ordinal % 10, "th")
                    name = f"{ordinal}{suffix} Period"
                else:
                    name = row_type

                tk.Label(
                    row,
                    text=name,
                    width=20,
                    anchor=tk.W,
                    bg=self.colors["light"],
                    fg=self.colors["dark"],
                ).pack(side=tk.LEFT, padx=(0, 8))
                start_entry = tk.Entry(row, width=10, font=("Arial", 10))
                start_entry.pack(side=tk.LEFT, padx=5)
                tk.Label(row, text="to", bg=self.colors["light"]).pack(side=tk.LEFT)
                end_entry = tk.Entry(row, width=10, font=("Arial", 10))
                end_entry.pack(side=tk.LEFT, padx=5)
                tk.Label(
                    row,
                    text="HH:MM",
                    font=("Arial", 8),
                    bg=self.colors["light"],
                    fg="#7f8c8d",
                ).pack(side=tk.LEFT, padx=4)
                row_data = {
                    "name": name,
                    "type": row_type,
                    "start": start_entry,
                    "end": end_entry,
                }
                day_rows[day_name].append(row_data)

                def remove_row(item=row, values=day_rows[day_name], data=row_data):
                    item.destroy()
                    values.remove(data)

                remove_button = tk.Button(
                    row,
                    text="Remove",
                    command=remove_row,
                    bg=self.colors["danger"],
                    fg="white",
                    font=("Arial", 8),
                )
                remove_button.pack(side=tk.RIGHT, padx=5)

            actions = tk.Frame(page, bg=self.colors["light"])
            actions.pack(fill=tk.X, pady=(10, 0))
            tk.Button(
                actions,
                text="Add Period",
                command=lambda selected_day=day, callback=add_row: callback(
                    "period", selected_day
                ),
                bg=self.colors["primary"],
                fg="white",
                font=("Arial", 9, "bold"),
            ).pack(side=tk.LEFT, padx=4)
            tk.Button(
                actions,
                text="Add Short Break",
                command=lambda selected_day=day, callback=add_row: callback(
                    "Short Break", selected_day
                ),
                bg=self.colors["info"],
                fg="white",
                font=("Arial", 9),
            ).pack(side=tk.LEFT, padx=4)
            tk.Button(
                actions,
                text="Add Lunch Break",
                command=lambda selected_day=day, callback=add_row: callback(
                    "Lunch Break", selected_day
                ),
                bg=self.colors["info"],
                fg="white",
                font=("Arial", 9),
            ).pack(side=tk.LEFT, padx=4)
            add_row("period", day)

        result = [None]

        def save_schedules():
            schedules = {}
            for day, rows in day_rows.items():
                periods = []
                previous_end = -1
                teaching_period_count = 0
                for row in rows:
                    start_text = row["start"].get().strip()
                    end_text = row["end"].get().strip()
                    try:
                        start_time = datetime.strptime(start_text, "%H:%M")
                        end_time = datetime.strptime(end_text, "%H:%M")
                    except ValueError:
                        messagebox.showwarning(
                            "Invalid Time",
                            f"Enter valid 24-hour start and end times for every entry on {day}.",
                            parent=dialog,
                        )
                        notebook.select(next(
                            index for index, name in enumerate(dates_list) if name == day
                        ))
                        row["start"].focus_set()
                        return
                    if (
                        start_time.strftime("%H:%M") != start_text
                        or end_time.strftime("%H:%M") != end_text
                    ):
                        messagebox.showwarning(
                            "Invalid Time",
                            f"Use the HH:MM format for every entry on {day}.",
                            parent=dialog,
                        )
                        row["start"].focus_set()
                        return
                    start_minutes = start_time.hour * 60 + start_time.minute
                    end_minutes = end_time.hour * 60 + end_time.minute
                    if end_minutes <= start_minutes or start_minutes < previous_end:
                        messagebox.showwarning(
                            "Invalid Time Order",
                            f"Times on {day} must end after they start and must not overlap.",
                            parent=dialog,
                        )
                        row["start"].focus_set()
                        return
                    previous_end = end_minutes
                    if row["type"] == "period":
                        teaching_period_count += 1
                    periods.append(
                        (
                            start_time.strftime("%H:%M"),
                            end_time.strftime("%H:%M"),
                            row["name"],
                        )
                    )
                if not teaching_period_count:
                    messagebox.showwarning(
                        "Missing Periods",
                        f"Add at least one teaching period for {day}.",
                        parent=dialog,
                    )
                    return
                schedules[day] = periods
            result[0] = schedules
            dialog.destroy()

        def cancel():
            dialog.destroy()

        button_frame = tk.Frame(dialog, bg=self.colors["light"])
        button_frame.pack(pady=12)
        tk.Button(
            button_frame,
            text="Save Times",
            command=save_schedules,
            bg=self.colors["success"],
            fg="white",
            font=("Arial", 10, "bold"),
            padx=20,
            pady=6,
        ).pack(side=tk.LEFT, padx=5)
        tk.Button(
            button_frame,
            text="Cancel",
            command=cancel,
            bg=self.colors["danger"],
            fg="white",
            font=("Arial", 10),
            padx=20,
            pady=6,
        ).pack(side=tk.LEFT, padx=5)
        dialog.bind("<Escape>", lambda event: cancel())
        dialog.wait_window()
        return result[0]

    def generate_schedule_with_double_periods(
        self, dates_list, departments_data, periods_by_day, use_double_periods=False
    ):
        """Generate schedule with double period support"""
        self.schedule = {}
        self.used_subjects_per_day = {}
        self.double_period_assignments = {}

        # Store subject pools
        for dept, subjects in departments_data.items():
            self.subject_pool[dept] = subjects.copy()

        # Generate schedule for each day
        for day_idx, day in enumerate(dates_list):
            self.schedule[day] = {}
            self.used_subjects_per_day[day] = {}
            self.double_period_assignments[day] = {}

            for dept in departments_data.keys():
                self.schedule[day][dept] = []
                self.used_subjects_per_day[day][dept] = []
                self.double_period_assignments[day][dept] = []

                # Prepare subjects with weights
                dept_subjects = departments_data[dept].copy()
                weighted_subjects = []

                for subject in dept_subjects:
                    weight = self.subject_weights.get(subject, 1.0)
                    # Add subject multiple times based on weight
                    count = max(1, int(weight))
                    weighted_subjects.extend([subject] * count)

                # Different shuffling strategy for each day
                if day_idx % 5 == 0:
                    random.shuffle(weighted_subjects)
                elif day_idx % 5 == 1:
                    if weighted_subjects:
                        weighted_subjects = (
                            weighted_subjects[-3:] + weighted_subjects[:-3]
                        )
                        random.shuffle(weighted_subjects)
                elif day_idx % 5 == 2:
                    weighted_subjects.reverse()
                    if len(weighted_subjects) > 1:
                        for _ in range(len(weighted_subjects) // 3):
                            indices = random.sample(range(len(weighted_subjects)), 2)
                            (
                                weighted_subjects[indices[0]],
                                weighted_subjects[indices[1]],
                            ) = (
                                weighted_subjects[indices[1]],
                                weighted_subjects[indices[0]],
                            )
                elif day_idx % 5 == 3:
                    # Group similar subjects
                    math_science = [
                        s
                        for s in weighted_subjects
                        if any(
                            x in s.lower()
                            for x in ["math", "science", "phy", "chem", "bio"]
                        )
                    ]
                    arts = [
                        s
                        for s in weighted_subjects
                        if any(
                            x in s.lower() for x in ["art", "music", "drama", "draw"]
                        )
                    ]
                    others = [
                        s
                        for s in weighted_subjects
                        if s not in math_science and s not in arts
                    ]
                    weighted_subjects = math_science + arts + others
                    random.shuffle(weighted_subjects)
                else:
                    for _ in range(3):
                        random.shuffle(weighted_subjects)

                subject_idx = 0
                double_period_count = 0
                max_double_per_day = (
                    self.double_period_preferences.get("max_per_day", 2)
                    if use_double_periods
                    else 0
                )

                periods = periods_by_day[day]

                # Assign subjects to periods
                i = 0
                while i < len(periods):
                    start, end, name = periods[i]

                    # Check for breaks
                    if "Break" in name or "Lunch" in name or "Fellowship" in name:
                        self.schedule[day][dept].append((start, end, name, "🧃 BREAK"))
                        i += 1
                        continue

                    # Check if this subject should be a common subject
                    is_common_subject = False
                    common_subject_idx = (
                        (day_idx + i) % len(self.common_subjects)
                        if self.common_subjects
                        else -1
                    )

                    if self.common_subjects and common_subject_idx >= 0:
                        subject = self.common_subjects[common_subject_idx]
                        is_common_subject = True
                    elif weighted_subjects:
                        subject = weighted_subjects[
                            subject_idx % len(weighted_subjects)
                        ]
                        subject_idx += 1
                    else:
                        subject = "Free Period"

                    # Handle double periods
                    is_double_period = False
                    if (
                        use_double_periods
                        and not is_common_subject
                        and double_period_count < max_double_per_day
                        and i + 1 < len(periods)
                        and "Period" in periods[i + 1][2]
                        and "Break" not in periods[i + 1][2]
                        and subject in self.double_period_preferences.get("enabled", [])
                    ):

                        # Check if next period is also a teaching period
                        next_start, next_end, next_name = periods[i + 1]
                        if "Break" not in next_name and "Lunch" not in next_name:
                            # Create a double period
                            is_double_period = True
                            double_period_count += 1

                            # Combine current and next period
                            combined_name = (
                                f"🔄 {name.split()[1]} & {next_name.split()[1]}"
                            )
                            self.schedule[day][dept].append(
                                (
                                    start,
                                    next_end,
                                    combined_name,
                                    f"⏰⏰ {subject} (Double Period)",
                                )
                            )
                            self.used_subjects_per_day[day][dept].append(subject)
                            self.double_period_assignments[day][dept].append(
                                (combined_name, subject)
                            )
                            i += 2  # Skip next period
                            continue

                    # Regular period assignment
                    prefix = "🔗" if is_common_subject else "📚"

                    self.schedule[day][dept].append(
                        (start, end, name, f"{prefix} {subject}")
                    )
                    self.used_subjects_per_day[day][dept].append(subject)

                    i += 1

    def time_table_scheduling(self):
        """Main timetable generation with double period support"""
        # Create a proper dialog for date input
        dialog = tk.Toplevel(self.root)
        dialog.title("📅 Enter Days")
        dialog.configure(bg=self.colors["light"])
        dialog.geometry("500x300")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()
        self.center_dialog(dialog)

        # Header
        header = tk.Frame(dialog, bg=self.colors["primary"], height=60)
        header.pack(fill=tk.X)

        tk.Label(
            header,
            text="📅 ENTER DAYS FOR TIMETABLE",
            font=("Arial", 16, "bold"),
            bg=self.colors["primary"],
            fg="white",
        ).pack(pady=15)

        # Content
        content = tk.Frame(dialog, bg=self.colors["light"], padx=30, pady=20)
        content.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            content,
            text="Enter days for the timetable (comma separated):\nExample: Monday, Tuesday, Wednesday, Thursday, Friday",
            font=("Arial", 10),
            bg=self.colors["light"],
            fg=self.colors["dark"],
            wraplength=400,
            justify=tk.LEFT,
        ).pack(pady=(0, 15))

        tk.Label(
            content,
            text="Days:",
            font=("Arial", 10, "bold"),
            bg=self.colors["light"],
            fg=self.colors["primary"],
        ).pack(pady=(10, 5))

        days_var = tk.StringVar()
        days_entry = tk.Entry(
            content,
            textvariable=days_var,
            font=("Arial", 11),
            width=40,
            relief=tk.SOLID,
            borderwidth=1,
        )
        days_entry.pack(pady=10)
        days_entry.focus_set()

        result = [None]  # Use list to store result for callback

        def on_ok():
            dates = days_var.get().strip()
            if not dates:
                messagebox.showwarning("Warning", "Please enter at least one day!")
                return
            result[0] = dates
            dialog.destroy()

        def on_cancel():
            result[0] = ""
            dialog.destroy()

        # Buttons
        btn_frame = tk.Frame(content, bg=self.colors["light"])
        btn_frame.pack(pady=20)

        tk.Button(
            btn_frame,
            text="OK (Enter)",
            command=on_ok,
            bg=self.colors["success"],
            fg="white",
            font=("Arial", 10, "bold"),
            padx=20,
            pady=5,
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=5)

        tk.Button(
            btn_frame,
            text="Cancel (Esc)",
            command=on_cancel,
            bg=self.colors["danger"],
            fg="white",
            font=("Arial", 10),
            padx=20,
            pady=5,
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=5)

        # Bind Enter and Escape keys
        dialog.bind("<Return>", lambda e: on_ok())
        dialog.bind("<Escape>", lambda e: on_cancel())

        dialog.wait_window()
        dates = result[0]

        if not dates:
            self.status_var.set("⚠️ Operation cancelled")
            return

        dates_list = [date.strip() for date in dates.split(",") if date.strip()]
        self.dates_list = dates_list

        if not dates_list:
            messagebox.showerror("Error", "Please enter valid days!")
            return

        # Ask about double periods
        use_double_periods = messagebox.askyesno(
            "Double Periods",
            "Do you want to enable DOUBLE PERIODS?\n\n"
            "Double periods combine two consecutive periods for the same subject.\n"
            "Suitable for: Mathematics, Science, Practical work, Projects.",
        )

        # Select grade level with a proper dialog
        grades = [
            "Grade 1",
            "Grade 2",
            "Grade 3",
            "Grade 4",
            "Grade 5",
            "Grade 6",
            "Grade 7",
            "Grade 8",
            "Grade 9",
            "Grade 10",
            "Grade 11",
            "Grade 12",
            "Grades 10-12 Combined",
        ]

        grade_dialog = tk.Toplevel(self.root)
        grade_dialog.title("🎓 Select Grade Level")
        grade_dialog.configure(bg=self.colors["light"])
        grade_dialog.geometry("500x400")
        grade_dialog.resizable(False, False)
        grade_dialog.transient(self.root)
        grade_dialog.grab_set()
        self.center_dialog(grade_dialog)

        # Header
        header = tk.Frame(grade_dialog, bg=self.colors["accent"], height=60)
        header.pack(fill=tk.X)

        tk.Label(
            header,
            text="🎓 SELECT GRADE LEVEL",
            font=("Arial", 16, "bold"),
            bg=self.colors["accent"],
            fg="white",
        ).pack(pady=15)

        # Content
        content = tk.Frame(grade_dialog, bg=self.colors["light"], padx=30, pady=20)
        content.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            content,
            text="Select the grade level for timetable generation:",
            font=("Arial", 10),
            bg=self.colors["light"],
            fg=self.colors["dark"],
            wraplength=400,
            justify=tk.LEFT,
        ).pack(pady=(0, 20))

        # Listbox for choices
        listbox_frame = tk.Frame(content, bg=self.colors["light"])
        listbox_frame.pack(fill=tk.BOTH, expand=True, pady=10)

        scrollbar = tk.Scrollbar(listbox_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        listbox = tk.Listbox(
            listbox_frame,
            font=("Arial", 11),
            selectmode=tk.SINGLE,
            yscrollcommand=scrollbar.set,
            height=8,
            relief=tk.SOLID,
            borderwidth=1,
        )
        listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        scrollbar.config(command=listbox.yview)

        for choice in grades:
            listbox.insert(tk.END, choice)

        grade_result = [None]

        def on_grade_ok():
            selection = listbox.curselection()
            if selection:
                grade_result[0] = listbox.get(selection[0])
                grade_dialog.destroy()
            else:
                messagebox.showwarning("Warning", "Please select a grade level!")

        def on_grade_cancel():
            grade_result[0] = ""
            grade_dialog.destroy()

        # Buttons
        btn_frame = tk.Frame(content, bg=self.colors["light"])
        btn_frame.pack(pady=20)

        tk.Button(
            btn_frame,
            text="OK (Enter)",
            command=on_grade_ok,
            bg=self.colors["success"],
            fg="white",
            font=("Arial", 10, "bold"),
            padx=20,
            pady=5,
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=5)

        tk.Button(
            btn_frame,
            text="Cancel (Esc)",
            command=on_grade_cancel,
            bg=self.colors["danger"],
            fg="white",
            font=("Arial", 10),
            padx=20,
            pady=5,
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=5)

        # Bind double click and Enter key
        listbox.bind("<Double-Button-1>", lambda e: on_grade_ok())
        grade_dialog.bind("<Return>", lambda e: on_grade_ok())
        grade_dialog.bind("<Escape>", lambda e: on_grade_cancel())

        grade_dialog.wait_window()
        grade_choice = grade_result[0]

        if not grade_choice:
            self.status_var.set("⚠️ No grade selected")
            return

        # Get appropriate period schedule
        periods_by_day = self.configure_day_schedules(dates_list)
        if not periods_by_day:
            self.status_var.set("⚠️ Period times were not configured")
            return

        # Handle different grade levels
        if grade_choice in [
            "Grade 1",
            "Grade 2",
            "Grade 3",
            "Grade 4",
            "Grade 5",
            "Grade 6",
        ]:
            # Primary grades - use dialog for subject input
            subject_dialog = tk.Toplevel(self.root)
            subject_dialog.title("📚 Enter Subjects")
            subject_dialog.configure(bg=self.colors["light"])
            subject_dialog.geometry("500x350")
            subject_dialog.resizable(False, False)
            subject_dialog.transient(self.root)
            subject_dialog.grab_set()
            self.center_dialog(subject_dialog)

            # Header
            header = tk.Frame(subject_dialog, bg=self.colors["secondary"], height=60)
            header.pack(fill=tk.X)

            tk.Label(
                header,
                text="📚 ENTER SUBJECTS",
                font=("Arial", 16, "bold"),
                bg=self.colors["secondary"],
                fg="white",
            ).pack(pady=15)

            # Content
            content = tk.Frame(
                subject_dialog, bg=self.colors["light"], padx=30, pady=20
            )
            content.pack(fill=tk.BOTH, expand=True)

            tk.Label(
                content,
                text=f"Enter the subjects for {grade_choice} (comma separated):\n\n"
                f"Suggested double period subjects: Mathematics, Language Arts, Science",
                font=("Arial", 10),
                bg=self.colors["light"],
                fg=self.colors["dark"],
                wraplength=400,
                justify=tk.LEFT,
            ).pack(pady=(0, 15))

            tk.Label(
                content,
                text="Subjects:",
                font=("Arial", 10, "bold"),
                bg=self.colors["light"],
                fg=self.colors["secondary"],
            ).pack(pady=(10, 5))

            subjects_var = tk.StringVar()
            subjects_entry = tk.Entry(
                content,
                textvariable=subjects_var,
                font=("Arial", 11),
                width=40,
                relief=tk.SOLID,
                borderwidth=1,
            )
            subjects_entry.pack(pady=10)
            subjects_entry.focus_set()

            subjects_result = [None]

            def on_subjects_ok():
                subjects = subjects_var.get().strip()
                if not subjects:
                    messagebox.showwarning(
                        "Warning", "Please enter at least one subject!"
                    )
                    return
                subjects_result[0] = subjects
                subject_dialog.destroy()

            def on_subjects_cancel():
                subjects_result[0] = ""
                subject_dialog.destroy()

            # Buttons
            btn_frame = tk.Frame(content, bg=self.colors["light"])
            btn_frame.pack(pady=20)

            tk.Button(
                btn_frame,
                text="OK (Enter)",
                command=on_subjects_ok,
                bg=self.colors["success"],
                fg="white",
                font=("Arial", 10, "bold"),
                padx=20,
                pady=5,
                cursor="hand2",
            ).pack(side=tk.LEFT, padx=5)

            tk.Button(
                btn_frame,
                text="Cancel (Esc)",
                command=on_subjects_cancel,
                bg=self.colors["danger"],
                fg="white",
                font=("Arial", 10),
                padx=20,
                pady=5,
                cursor="hand2",
            ).pack(side=tk.LEFT, padx=5)

            # Bind Enter and Escape keys
            subject_dialog.bind("<Return>", lambda e: on_subjects_ok())
            subject_dialog.bind("<Escape>", lambda e: on_subjects_cancel())

            subject_dialog.wait_window()
            subjects = subjects_result[0]

            if not subjects:
                self.status_var.set("⚠️ No subjects entered")
                return

            subjects_list = [s.strip() for s in subjects.split(",") if s.strip()]
            self.department_specific = {"General": subjects_list}
            self.update_settings_display()

            departments_data = {"General": subjects_list}
            self.generate_schedule_with_double_periods(
                dates_list, departments_data, periods_by_day, use_double_periods
            )

            self.status_var.set(f"✅ Timetable generated for {grade_choice}!")
            messagebox.showinfo(
                "Success",
                f"🎉 Timetable successfully generated!\n\n"
                f"Grade: {grade_choice}\n"
                f"Double Periods: {'Enabled' if use_double_periods else 'Disabled'}\n"
                f"Days: {len(dates_list)}\n"
                f"Subjects: {len(subjects_list)}",
            )
            self.view_timetable()

        elif grade_choice in ["Grade 7", "Grade 8", "Grade 9"]:
            # Middle school - similar dialog for subject input
            subject_dialog = tk.Toplevel(self.root)
            subject_dialog.title("📚 Enter Subjects")
            subject_dialog.configure(bg=self.colors["light"])
            subject_dialog.geometry("500x350")
            subject_dialog.resizable(False, False)
            subject_dialog.transient(self.root)
            subject_dialog.grab_set()
            self.center_dialog(subject_dialog)

            # Header
            header = tk.Frame(subject_dialog, bg=self.colors["secondary"], height=60)
            header.pack(fill=tk.X)

            tk.Label(
                header,
                text="📚 ENTER SUBJECTS",
                font=("Arial", 16, "bold"),
                bg=self.colors["secondary"],
                fg="white",
            ).pack(pady=15)

            # Content
            content = tk.Frame(
                subject_dialog, bg=self.colors["light"], padx=30, pady=20
            )
            content.pack(fill=tk.BOTH, expand=True)

            tk.Label(
                content,
                text=f"Enter the subjects for {grade_choice} (comma separated):\n\n"
                f"Suggested double period subjects: Mathematics, Science, English",
                font=("Arial", 10),
                bg=self.colors["light"],
                fg=self.colors["dark"],
                wraplength=400,
                justify=tk.LEFT,
            ).pack(pady=(0, 15))

            tk.Label(
                content,
                text="Subjects:",
                font=("Arial", 10, "bold"),
                bg=self.colors["light"],
                fg=self.colors["secondary"],
            ).pack(pady=(10, 5))

            subjects_var = tk.StringVar()
            subjects_entry = tk.Entry(
                content,
                textvariable=subjects_var,
                font=("Arial", 11),
                width=40,
                relief=tk.SOLID,
                borderwidth=1,
            )
            subjects_entry.pack(pady=10)
            subjects_entry.focus_set()

            subjects_result = [None]

            def on_subjects_ok():
                subjects = subjects_var.get().strip()
                if not subjects:
                    messagebox.showwarning(
                        "Warning", "Please enter at least one subject!"
                    )
                    return
                subjects_result[0] = subjects
                subject_dialog.destroy()

            def on_subjects_cancel():
                subjects_result[0] = ""
                subject_dialog.destroy()

            # Buttons
            btn_frame = tk.Frame(content, bg=self.colors["light"])
            btn_frame.pack(pady=20)

            tk.Button(
                btn_frame,
                text="OK (Enter)",
                command=on_subjects_ok,
                bg=self.colors["success"],
                fg="white",
                font=("Arial", 10, "bold"),
                padx=20,
                pady=5,
                cursor="hand2",
            ).pack(side=tk.LEFT, padx=5)

            tk.Button(
                btn_frame,
                text="Cancel (Esc)",
                command=on_subjects_cancel,
                bg=self.colors["danger"],
                fg="white",
                font=("Arial", 10),
                padx=20,
                pady=5,
                cursor="hand2",
            ).pack(side=tk.LEFT, padx=5)

            # Bind Enter and Escape keys
            subject_dialog.bind("<Return>", lambda e: on_subjects_ok())
            subject_dialog.bind("<Escape>", lambda e: on_subjects_cancel())

            subject_dialog.wait_window()
            subjects = subjects_result[0]

            if not subjects:
                self.status_var.set("⚠️ No subjects entered")
                return

            subjects_list = [s.strip() for s in subjects.split(",") if s.strip()]
            self.department_specific = {"General": subjects_list}
            self.update_settings_display()

            departments_data = {"General": subjects_list}
            self.generate_schedule_with_double_periods(
                dates_list, departments_data, periods_by_day, use_double_periods
            )

            self.status_var.set(f"✅ Timetable generated for {grade_choice}!")
            messagebox.showinfo(
                "Success",
                f"🎉 Timetable successfully generated!\n\n"
                f"Grade: {grade_choice}\n"
                f"Double Periods: {'Enabled' if use_double_periods else 'Disabled'}\n"
                f"Days: {len(dates_list)}\n"
                f"Subjects: {len(subjects_list)}",
            )
            self.view_timetable()

        else:
            # High school with departments
            if not self.common_subjects:
                response = messagebox.askyesno(
                    "Common Subjects",
                    "No common subjects set yet.\n\n"
                    "Do you want to set common subjects now?",
                )
                if response:
                    self.set_common_subjects()

            # Select departments
            departments = ["Science", "Arts", "Commerce", "All Three Departments"]

            dept_dialog = tk.Toplevel(self.root)
            dept_dialog.title("🏫 Select Departments")
            dept_dialog.configure(bg=self.colors["light"])
            dept_dialog.geometry("500x400")
            dept_dialog.resizable(False, False)
            dept_dialog.transient(self.root)
            dept_dialog.grab_set()
            self.center_dialog(dept_dialog)

            # Header
            header = tk.Frame(dept_dialog, bg=self.colors["warning"], height=60)
            header.pack(fill=tk.X)

            tk.Label(
                header,
                text="🏫 SELECT DEPARTMENTS",
                font=("Arial", 16, "bold"),
                bg=self.colors["warning"],
                fg="white",
            ).pack(pady=15)

            # Content
            content = tk.Frame(dept_dialog, bg=self.colors["light"], padx=30, pady=20)
            content.pack(fill=tk.BOTH, expand=True)

            tk.Label(
                content,
                text="Select which departments to include in the timetable:",
                font=("Arial", 10),
                bg=self.colors["light"],
                fg=self.colors["dark"],
                wraplength=400,
                justify=tk.LEFT,
            ).pack(pady=(0, 20))

            # Listbox for departments
            listbox_frame = tk.Frame(content, bg=self.colors["light"])
            listbox_frame.pack(fill=tk.BOTH, expand=True, pady=10)

            scrollbar = tk.Scrollbar(listbox_frame)
            scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

            listbox = tk.Listbox(
                listbox_frame,
                font=("Arial", 11),
                selectmode=tk.SINGLE,
                yscrollcommand=scrollbar.set,
                height=5,
                relief=tk.SOLID,
                borderwidth=1,
            )
            listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

            scrollbar.config(command=listbox.yview)

            for dept in departments:
                listbox.insert(tk.END, dept)

            dept_result = [None]

            def on_dept_ok():
                selection = listbox.curselection()
                if selection:
                    dept_result[0] = listbox.get(selection[0])
                    dept_dialog.destroy()
                else:
                    messagebox.showwarning("Warning", "Please select a department!")

            def on_dept_cancel():
                dept_result[0] = ""
                dept_dialog.destroy()

            # Buttons
            btn_frame = tk.Frame(content, bg=self.colors["light"])
            btn_frame.pack(pady=20)

            tk.Button(
                btn_frame,
                text="OK (Enter)",
                command=on_dept_ok,
                bg=self.colors["success"],
                fg="white",
                font=("Arial", 10, "bold"),
                padx=20,
                pady=5,
                cursor="hand2",
            ).pack(side=tk.LEFT, padx=5)

            tk.Button(
                btn_frame,
                text="Cancel (Esc)",
                command=on_dept_cancel,
                bg=self.colors["danger"],
                fg="white",
                font=("Arial", 10),
                padx=20,
                pady=5,
                cursor="hand2",
            ).pack(side=tk.LEFT, padx=5)

            # Bind keys
            listbox.bind("<Double-Button-1>", lambda e: on_dept_ok())
            dept_dialog.bind("<Return>", lambda e: on_dept_ok())
            dept_dialog.bind("<Escape>", lambda e: on_dept_cancel())

            dept_dialog.wait_window()
            dept_choice = dept_result[0]

            if not dept_choice:
                self.status_var.set("⚠️ No department selected")
                return

            # Determine departments
            if "All Three" in dept_choice:
                selected_departments = ["Science", "Arts", "Commerce"]
            else:
                selected_departments = [dept_choice]

            # Get department-specific subjects
            self.department_specific = {}
            departments_data = {}

            for dept in selected_departments:
                subject_dialog = tk.Toplevel(self.root)
                subject_dialog.title(f"📚 {dept} Subjects")
                subject_dialog.configure(bg=self.colors["light"])
                subject_dialog.geometry("500x400")
                subject_dialog.resizable(False, False)
                subject_dialog.transient(self.root)
                subject_dialog.grab_set()
                self.center_dialog(subject_dialog)

                # Header
                header = tk.Frame(
                    subject_dialog, bg=self.colors["secondary"], height=60
                )
                header.pack(fill=tk.X)

                tk.Label(
                    header,
                    text=f"📚 {dept.upper()} SUBJECTS",
                    font=("Arial", 16, "bold"),
                    bg=self.colors["secondary"],
                    fg="white",
                ).pack(pady=15)

                # Content
                content = tk.Frame(
                    subject_dialog, bg=self.colors["light"], padx=30, pady=20
                )
                content.pack(fill=tk.BOTH, expand=True)

                tk.Label(
                    content,
                    text=f"Enter subjects specific to {dept} department (comma separated):\n\n"
                    f"Common subjects: {', '.join(self.common_subjects) if self.common_subjects else 'None'}\n\n"
                    f"Suggested double period subjects:\n"
                    f"- Science: Physics, Chemistry, Biology, Computer Science\n"
                    f"- Arts: Art, Music, Drama, History\n"
                    f"- Commerce: Accounts, Business Studies, Economics",
                    font=("Arial", 10),
                    bg=self.colors["light"],
                    fg=self.colors["dark"],
                    wraplength=400,
                    justify=tk.LEFT,
                ).pack(pady=(0, 15))

                tk.Label(
                    content,
                    text=f"{dept} Subjects:",
                    font=("Arial", 10, "bold"),
                    bg=self.colors["light"],
                    fg=self.colors["secondary"],
                ).pack(pady=(10, 5))

                subjects_var = tk.StringVar()
                subjects_entry = tk.Entry(
                    content,
                    textvariable=subjects_var,
                    font=("Arial", 11),
                    width=40,
                    relief=tk.SOLID,
                    borderwidth=1,
                )
                subjects_entry.pack(pady=10)
                subjects_entry.focus_set()

                dept_subjects_result = [None]

                def on_dept_subjects_ok():
                    subjects = subjects_var.get().strip()
                    dept_subjects_result[0] = subjects
                    subject_dialog.destroy()

                def on_dept_subjects_cancel():
                    dept_subjects_result[0] = ""
                    subject_dialog.destroy()

                # Buttons
                btn_frame = tk.Frame(content, bg=self.colors["light"])
                btn_frame.pack(pady=20)

                tk.Button(
                    btn_frame,
                    text="OK (Enter)",
                    command=on_dept_subjects_ok,
                    bg=self.colors["success"],
                    fg="white",
                    font=("Arial", 10, "bold"),
                    padx=20,
                    pady=5,
                    cursor="hand2",
                ).pack(side=tk.LEFT, padx=5)

                tk.Button(
                    btn_frame,
                    text="Cancel (Esc)",
                    command=on_dept_subjects_cancel,
                    bg=self.colors["danger"],
                    fg="white",
                    font=("Arial", 10),
                    padx=20,
                    pady=5,
                    cursor="hand2",
                ).pack(side=tk.LEFT, padx=5)

                # Bind keys
                subject_dialog.bind("<Return>", lambda e: on_dept_subjects_ok())
                subject_dialog.bind("<Escape>", lambda e: on_dept_subjects_cancel())

                subject_dialog.wait_window()
                subjects = dept_subjects_result[0]

                if subjects:
                    subjects_list = [
                        s.strip() for s in subjects.split(",") if s.strip()
                    ]
                    self.department_specific[dept] = subjects_list
                    departments_data[dept] = subjects_list
                else:
                    departments_data[dept] = ["Free Period"]

            if not departments_data:
                self.status_var.set("❌ No department data entered")
                return

            self.update_settings_display()

            # Generate timetable
            self.status_var.set("⏳ Generating timetable with advanced features...")
            self.generate_schedule_with_double_periods(
                dates_list, departments_data, periods_by_day, use_double_periods
            )

            self.status_var.set(f"✅ Timetable generated for {grade_choice}!")
            messagebox.showinfo(
                "Success",
                f"🎉 Timetable successfully generated!\n\n"
                f"Grade: {grade_choice}\n"
                f"Departments: {', '.join(selected_departments)}\n"
                f"Double Periods: {'Enabled' if use_double_periods else 'Disabled'}\n"
                f"Common Subjects: {len(self.common_subjects)}\n"
                f"Days: {len(dates_list)}",
            )

            self.view_timetable()

    def view_timetable(self):
        """Display the generated timetable with double period support"""
        if not self.schedule:
            messagebox.showinfo(
                "No Timetable", "📭 No timetable has been generated yet."
            )
            self.status_var.set("ℹ️ No timetable data available")
            return

        # Create timetable viewer window
        view_window = tk.Toplevel(self.root)
        view_window.title("📅 Advanced School Timetable")
        view_window.configure(bg=self.colors["light"])
        view_window.geometry("1200x800")

        # Center the window
        self.center_dialog(view_window)

        # Header
        header_frame = tk.Frame(view_window, bg=self.colors["common"], height=120)
        header_frame.pack(fill=tk.X)

        tk.Label(
            header_frame,
            text="📚 ADVANCED SCHOOL TIMETABLE",
            font=("Helvetica", 22, "bold"),
            bg=self.colors["common"],
            fg="white",
        ).pack(pady=10)

        subtitle = "🔄 Daily Variation | ⏰ Double Periods | 🔗 Common Subjects | ⚖️ Weighted Scheduling"
        tk.Label(
            header_frame,
            text=subtitle,
            font=("Arial", 11),
            bg=self.colors["common"],
            fg="white",
        ).pack()

        # Features summary
        first_day = list(self.schedule.keys())[0]
        departments = list(self.schedule[first_day].keys())

        summary_text = (
            f"Days: {len(self.schedule)} | Departments: {len(departments)} | "
        )
        if self.double_period_preferences:
            summary_text += f"Double Periods: Enabled | "
        if self.subject_weights:
            summary_text += f"Weighted Subjects: {len(self.subject_weights)}"

        tk.Label(
            header_frame,
            text=summary_text,
            font=("Arial", 10),
            bg=self.colors["common"],
            fg="white",
        ).pack(pady=5)

        # Create notebook for different views
        notebook = ttk.Notebook(view_window)
        notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # Department tabs
        for dept in departments:
            dept_frame = tk.Frame(notebook, bg=self.colors["light"])
            notebook.add(dept_frame, text=f"{dept}")

            # Department header
            dept_color = self.colors.get(dept.lower(), self.colors["primary"])

            dept_header = tk.Frame(dept_frame, bg=dept_color, height=40)
            dept_header.pack(fill=tk.X, pady=(0, 10))

            tk.Label(
                dept_header,
                text=f"{dept.upper()} DEPARTMENT - ADVANCED SCHEDULING",
                font=("Arial", 14, "bold"),
                bg=dept_color,
                fg="white",
            ).pack(pady=10)

            # Create text widget with scrollbar
            text_frame = tk.Frame(dept_frame, bg=self.colors["light"])
            text_frame.pack(fill=tk.BOTH, expand=True)

            text_widget = tk.Text(
                text_frame,
                wrap=tk.WORD,
                font=("Courier New", 9),
                bg="#f8f9fa",
                fg="#2c3e50",
                relief=tk.FLAT,
                padx=20,
                pady=20,
            )

            scrollbar = tk.Scrollbar(text_frame, command=text_widget.yview)
            text_widget.configure(yscrollcommand=scrollbar.set)

            scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
            text_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

            # Generate timetable text
            timetable_str = "=" * 90 + "\n"
            timetable_str += f" " * 30 + f"{dept.upper()} DEPARTMENT TIMETABLE\n"
            timetable_str += "=" * 90 + "\n\n"

            # Configuration info
            if self.common_subjects:
                timetable_str += f"🔗 Common Subjects ({len(self.common_subjects)}): {', '.join(self.common_subjects)}\n"
            if dept in self.department_specific:
                timetable_str += f"📚 Department Subjects ({len(self.department_specific[dept])}): {', '.join(self.department_specific[dept])}\n"

            if self.double_period_preferences:
                double_count = 0
                for day in self.double_period_assignments:
                    if dept in self.double_period_assignments[day]:
                        double_count += len(self.double_period_assignments[day][dept])
                if double_count > 0:
                    timetable_str += f"⏰ Double Periods: {double_count} scheduled\n"

            timetable_str += "-" * 90 + "\n\n"

            # Daily schedule
            for day in self.schedule:
                if dept in self.schedule[day]:
                    timetable_str += f"\n{'='*80}\n"
                    timetable_str += f"📌 {day.upper():^78}\n"
                    timetable_str += f"{'='*80}\n\n"

                    # Display schedule
                    for entry in self.schedule[day][dept]:
                        if len(entry) == 4:
                            start, end, period_name, subject = entry
                            time_slot = f"{start}-{end}"
                            timetable_str += (
                                f"{time_slot:12} {period_name:40} → {subject}\n"
                            )

                    # Show double periods for this day
                    if dept in self.double_period_assignments.get(day, {}):
                        double_periods = self.double_period_assignments[day][dept]
                        if double_periods:
                            timetable_str += f"\n⏰ Double Periods today:\n"
                            for period_name, subject in double_periods:
                                timetable_str += f"   • {period_name}: {subject}\n"

                    # Show subject weights if available
                    if self.subject_weights and dept in self.department_specific:
                        used_today = self.used_subjects_per_day.get(day, {}).get(
                            dept, []
                        )
                        if used_today:
                            subject_names = []
                            for s in used_today:
                                clean_subject = (
                                    s.replace("🔗 ", "")
                                    .replace("📚 ", "")
                                    .replace("⏰⏰ ", "")
                                    .replace(" (Double Period)", "")
                                    .strip()
                                )
                                subject_names.append(clean_subject)

                            timetable_str += f"\n📋 Subjects used today ({len(set(subject_names))}):\n"
                            for subject in set(subject_names):
                                count = subject_names.count(subject)
                                weight = self.subject_weights.get(subject, 1.0)
                                timetable_str += f"   • {subject}: {count} times (weight: {weight})\n"

                    timetable_str += "\n"

            text_widget.insert(1.0, timetable_str)
            text_widget.config(state=tk.DISABLED)

        # Control buttons
        control_frame = tk.Frame(view_window, bg=self.colors["light"], pady=10)
        control_frame.pack(fill=tk.X)

        tk.Button(
            control_frame,
            text="💾 Save All",
            command=self.save_all_timetables,
            bg=self.colors["success"],
            fg="white",
            font=("Arial", 10, "bold"),
            padx=15,
            pady=5,
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=5)

        tk.Button(
            control_frame,
            text="📈 View Statistics",
            command=self.show_stats,
            bg=self.colors["info"],
            fg="white",
            font=("Arial", 10, "bold"),
            padx=15,
            pady=5,
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=5)

        tk.Button(
            control_frame,
            text="🖨️ Print",
            command=self.print_timetable,
            bg=self.colors["warning"],
            fg="white",
            font=("Arial", 10, "bold"),
            padx=15,
            pady=5,
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=5)

        tk.Button(
            control_frame,
            text="❌ Close",
            command=view_window.destroy,
            bg=self.colors["danger"],
            fg="white",
            font=("Arial", 10, "bold"),
            padx=15,
            pady=5,
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=5)

        self.status_var.set(
            f"👀 Viewing advanced timetable with {len(departments)} departments"
        )

    def show_stats(self):
        """Display statistics about the generated timetable"""
        if not self.schedule:
            messagebox.showinfo("Info", "No timetable generated yet.")
            return

        stats = "📊 TIMETABLE STATISTICS\n"
        stats += "=" * 60 + "\n\n"

        # Basic stats
        total_days = len(self.schedule)
        first_day = list(self.schedule.keys())[0]
        departments = list(self.schedule[first_day].keys())
        total_depts = len(departments)

        stats += f"📅 Total Days: {total_days}\n"
        stats += f"🏫 Total Departments: {total_depts}\n"
        stats += f"📚 Common Subjects: {len(self.common_subjects)}\n"

        # Department-specific stats
        stats += "\n📋 DEPARTMENT DETAILS:\n"
        stats += "-" * 40 + "\n"
        for dept in departments:
            if dept in self.department_specific:
                stats += f"{dept}: {len(self.department_specific[dept])} subjects\n"

        # Double period stats
        if self.double_period_preferences:
            stats += "\n⏰ DOUBLE PERIODS:\n"
            stats += "-" * 40 + "\n"
            enabled = len(self.double_period_preferences.get("enabled", []))
            max_per_day = self.double_period_preferences.get("max_per_day", 0)
            stats += f"Enabled subjects: {enabled}\n"
            stats += f"Max per day: {max_per_day}\n"

            # Count actual double periods
            total_double = 0
            for day in self.double_period_assignments:
                for dept in self.double_period_assignments[day]:
                    total_double += len(self.double_period_assignments[day][dept])
            stats += f"Total scheduled: {total_double}\n"

        # Subject weight stats
        if self.subject_weights:
            stats += "\n⚖️ SUBJECT WEIGHTS:\n"
            stats += "-" * 40 + "\n"
            stats += f"Weighted subjects: {len(self.subject_weights)}\n"
            if self.subject_weights:
                avg_weight = sum(self.subject_weights.values()) / len(
                    self.subject_weights
                )
                stats += f"Average weight: {avg_weight:.2f}\n"

        self.show_custom_dialog("Statistics", stats, self.colors["info"])

    def save_all_timetables(self):
        """Save all timetables to text files"""
        if not self.schedule:
            messagebox.showwarning("Warning", "No timetable to save!")
            return

        # Ask for directory
        folder = filedialog.askdirectory(title="Select folder to save timetables")
        if not folder:
            return

        # Save main timetable
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        # Save each department's timetable
        first_day = list(self.schedule.keys())[0]
        departments = list(self.schedule[first_day].keys())

        saved_files = []

        for dept in departments:
            filename = os.path.join(folder, f"timetable_{dept}_{timestamp}.txt")

            with open(filename, "w", encoding="utf-8") as f:
                f.write(f"{'='*80}\n")
                f.write(f"{dept.upper()} DEPARTMENT TIMETABLE\n")
                f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write(f"{'='*80}\n\n")

                if self.common_subjects:
                    f.write(f"Common Subjects: {', '.join(self.common_subjects)}\n")

                for day in self.schedule:
                    if dept in self.schedule[day]:
                        f.write(f"\n{'='*60}\n")
                        f.write(f"{day.upper()}\n")
                        f.write(f"{'='*60}\n\n")

                        for entry in self.schedule[day][dept]:
                            if len(entry) == 4:
                                start, end, period_name, subject = entry
                                f.write(
                                    f"{start}-{end}: {period_name:30} -> {subject}\n"
                                )

            saved_files.append(filename)

        # Save configuration
        config_file = os.path.join(folder, f"config_{timestamp}.json")
        config = {
            "common_subjects": self.common_subjects,
            "department_specific": self.department_specific,
            "double_period_preferences": self.double_period_preferences,
            "subject_weights": self.subject_weights,
            "generated_date": datetime.now().isoformat(),
        }

        with open(config_file, "w") as f:
            json.dump(config, f, indent=2)

        saved_files.append(config_file)

        self.status_var.set(f"✅ Saved {len(saved_files)} files to {folder}")
        messagebox.showinfo(
            "Success",
            f"Timetables saved successfully!\n\n"
            f"Location: {folder}\n"
            f"Files: {len(saved_files)}\n"
            f"Including: {len(departments)} department timetables + configuration",
        )

    def print_timetable(self):
        """Print the timetable"""
        if not self.schedule:
            messagebox.showwarning("Warning", "No timetable to print!")
            return

        # Create a simple print preview
        print_window = tk.Toplevel(self.root)
        print_window.title("🖨️ Print Preview")
        print_window.geometry("800x600")
        print_window.configure(bg=self.colors["light"])
        self.center_dialog(print_window)

        text_widget = tk.Text(
            print_window, wrap=tk.WORD, font=("Courier New", 9), bg="white", fg="black"
        )

        scrollbar = tk.Scrollbar(print_window, command=text_widget.yview)
        text_widget.configure(yscrollcommand=scrollbar.set)

        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        text_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Generate printable content
        first_day = list(self.schedule.keys())[0]
        departments = list(self.schedule[first_day].keys())

        printable = f"{'='*80}\n"
        printable += "SCHOOL TIMETABLE - PRINT VERSION\n"
        printable += f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
        printable += f"{'='*80}\n\n"

        for dept in departments:
            printable += f"\n{'='*60}\n"
            printable += f"{dept.upper()} DEPARTMENT\n"
            printable += f"{'='*60}\n\n"

            for day in self.schedule:
                if dept in self.schedule[day]:
                    printable += f"{day}:\n"
                    printable += "-" * 40 + "\n"

                    for entry in self.schedule[day][dept]:
                        if len(entry) == 4:
                            start, end, period_name, subject = entry
                            printable += f"{start}-{end}: {subject}\n"

                    printable += "\n"

        text_widget.insert(1.0, printable)
        text_widget.config(state=tk.DISABLED)

        def do_print():
            # This is a simple implementation - in production you might want
            # to use a proper printing library or export to PDF
            messagebox.showinfo(
                "Print",
                "For best printing results:\n"
                "1. Copy the content\n"
                "2. Paste into a word processor\n"
                "3. Adjust formatting as needed\n"
                "4. Print from there",
            )

        # Print button
        btn_frame = tk.Frame(print_window, bg=self.colors["light"], pady=10)
        btn_frame.pack(fill=tk.X)

        tk.Button(
            btn_frame,
            text="🖨️ Print",
            command=do_print,
            bg=self.colors["warning"],
            fg="white",
            font=("Arial", 10, "bold"),
            padx=15,
            pady=5,
        ).pack(side=tk.LEFT, padx=5)

        tk.Button(
            btn_frame,
            text="❌ Close",
            command=print_window.destroy,
            bg=self.colors["danger"],
            fg="white",
            font=("Arial", 10),
            padx=15,
            pady=5,
        ).pack(side=tk.LEFT, padx=5)

    def clear_timetable(self):
        """Clear all timetable data"""
        if messagebox.askyesno(
            "Confirm Clear",
            "Are you sure you want to clear ALL timetable data?\n\n"
            "This will remove:\n"
            "• Generated timetables\n"
            "• Subject configurations\n"
            "• Double period settings\n"
            "• Subject weights\n\n"
            "This action cannot be undone!",
        ):
            self.schedule = {}
            self.common_subjects = []
            self.department_specific = {}
            self.dates_list = []
            self.subject_pool = {}
            self.used_subjects_per_day = {}
            self.double_period_assignments = {}
            self.subject_weights = {}
            self.double_period_preferences = {}

            self.update_settings_display()
            self.status_var.set("✅ All data cleared")
            messagebox.showinfo("Cleared", "All timetable data has been cleared.")

    def check_daily_variation(self):
        """Check daily variation in subjects"""
        if not self.schedule:
            messagebox.showinfo("Info", "No timetable generated yet.")
            return

        variation_report = "🔄 DAILY VARIATION REPORT\n"
        variation_report += "=" * 80 + "\n\n"

        first_day = list(self.schedule.keys())[0]
        departments = list(self.schedule[first_day].keys())

        for dept in departments:
            variation_report += f"\n{dept.upper()} DEPARTMENT:\n"
            variation_report += "-" * 40 + "\n"

            # Collect all subjects used each day
            daily_subjects = {}
            for day in self.schedule:
                if dept in self.schedule[day]:
                    subjects_today = []
                    for entry in self.schedule[day][dept]:
                        if len(entry) == 4:
                            _, _, _, subject = entry
                            # Clean subject name
                            clean_subject = (
                                subject.replace("🔗 ", "")
                                .replace("📚 ", "")
                                .replace("⏰⏰ ", "")
                                .replace(" (Double Period)", "")
                                .strip()
                            )
                            if clean_subject not in ["🧃 BREAK", "🎯 Free Period"]:
                                subjects_today.append(clean_subject)
                    daily_subjects[day] = set(subjects_today)

            # Calculate variation
            if len(daily_subjects) > 1:
                days = list(daily_subjects.keys())
                variation_report += f"Days analyzed: {len(days)}\n"

                # Check for consistent subjects
                all_subjects = set()
                for day_set in daily_subjects.values():
                    all_subjects.update(day_set)

                variation_report += f"Total unique subjects: {len(all_subjects)}\n"

                # Check overlap between days
                for i in range(len(days) - 1):
                    day1 = days[i]
                    day2 = days[i + 1]
                    set1 = daily_subjects[day1]
                    set2 = daily_subjects[day2]

                    common = set1.intersection(set2)
                    unique_to_day1 = set1 - set2
                    unique_to_day2 = set2 - set1

                    variation_report += f"\n{day1} vs {day2}:\n"
                    variation_report += f"  Common subjects: {len(common)}\n"
                    variation_report += f"  Unique to {day1}: {len(unique_to_day1)}\n"
                    variation_report += f"  Unique to {day2}: {len(unique_to_day2)}\n"

        self.show_custom_dialog(
            "Daily Variation Report", variation_report, self.colors["accent"]
        )

    def show_custom_dialog(self, title, message, color):
        """Show a custom styled dialog"""
        dialog = tk.Toplevel(self.root)
        dialog.title(title)
        dialog.configure(bg=self.colors["light"])
        dialog.geometry("600x500")
        dialog.resizable(True, True)
        dialog.transient(self.root)
        self.center_dialog(dialog)

        # Header
        header = tk.Frame(dialog, bg=color, height=60)
        header.pack(fill=tk.X)

        tk.Label(
            header,
            text=title,
            font=("Arial", 14, "bold"),
            bg=color,
            fg="white",
        ).pack(pady=15)

        # Content with scrollbar
        content = tk.Frame(dialog, bg=self.colors["light"])
        content.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        text_widget = tk.Text(
            content,
            wrap=tk.WORD,
            font=("Courier New", 9),
            bg="white",
            fg="black",
            relief=tk.FLAT,
        )

        scrollbar = tk.Scrollbar(content, command=text_widget.yview)
        text_widget.configure(yscrollcommand=scrollbar.set)

        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        text_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        text_widget.insert(1.0, message)
        text_widget.config(state=tk.DISABLED)

        # Close button
        btn_frame = tk.Frame(dialog, bg=self.colors["light"], pady=10)
        btn_frame.pack(fill=tk.X)

        tk.Button(
            btn_frame,
            text="❌ Close",
            command=dialog.destroy,
            bg=self.colors["danger"],
            fg="white",
            font=("Arial", 10, "bold"),
            padx=20,
            pady=5,
            cursor="hand2",
        ).pack()

    def set_double_period_preferences(self):
        """Set which subjects can have double periods"""
        # Get all subjects (common + department)
        all_subjects = set(self.common_subjects)
        for dept_subjects in self.department_specific.values():
            all_subjects.update(dept_subjects)

        if not all_subjects:
            messagebox.showwarning("Warning", "Please set subjects first!")
            return

        dialog = tk.Toplevel(self.root)
        dialog.title("⏰ Set Double Period Preferences")
        dialog.configure(bg=self.colors["light"])
        dialog.geometry("600x500")
        dialog.resizable(False, False)
        self.center_dialog(dialog)

        # Header
        header = tk.Frame(dialog, bg=self.colors["double_period"], height=60)
        header.pack(fill=tk.X)

        tk.Label(
            header,
            text="⏰ DOUBLE PERIOD CONFIGURATION",
            font=("Arial", 16, "bold"),
            bg=self.colors["double_period"],
            fg="white",
        ).pack(pady=15)

        # Content
        content = tk.Frame(dialog, bg=self.colors["light"], padx=30, pady=20)
        content.pack(fill=tk.BOTH, expand=True)

        explanation = """Double periods combine two consecutive periods for the same subject.

Select which subjects can have double periods:"""

        tk.Label(
            content,
            text=explanation,
            font=("Arial", 10),
            bg=self.colors["light"],
            fg=self.colors["dark"],
            wraplength=500,
            justify=tk.LEFT,
        ).pack(pady=(0, 15))

        # Create checkboxes for each subject
        double_period_vars = {}
        checkboxes_frame = tk.Frame(content, bg=self.colors["light"])
        checkboxes_frame.pack(fill=tk.BOTH, expand=True)

        # Create a canvas with scrollbar for many subjects
        canvas = tk.Canvas(checkboxes_frame, bg=self.colors["light"], height=200)
        scrollbar = tk.Scrollbar(
            checkboxes_frame, orient="vertical", command=canvas.yview
        )
        inner_frame = tk.Frame(canvas, bg=self.colors["light"])

        canvas.create_window((0, 0), window=inner_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        for i, subject in enumerate(sorted(all_subjects)):
            var = tk.BooleanVar(
                value=subject in self.double_period_preferences.get("enabled", [])
            )
            double_period_vars[subject] = var
            cb = tk.Checkbutton(
                inner_frame,
                text=subject,
                variable=var,
                bg=self.colors["light"],
                font=("Arial", 10),
            )
            cb.grid(row=i, column=0, sticky="w", padx=5, pady=2)

        # Update scrollregion after widgets are created
        inner_frame.update_idletasks()
        canvas.config(scrollregion=canvas.bbox("all"))

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Max double periods per day
        tk.Label(
            content,
            text="\nMaximum double periods per day:",
            font=("Arial", 10, "bold"),
            bg=self.colors["light"],
            fg=self.colors["dark"],
        ).pack(pady=(10, 5))

        max_double_var = tk.StringVar(
            value=str(self.double_period_preferences.get("max_per_day", 2))
        )
        max_spinbox = tk.Spinbox(
            content,
            from_=0,
            to=10,
            textvariable=max_double_var,
            width=10,
            font=("Arial", 10),
        )
        max_spinbox.pack(pady=(0, 20))

        def save_double_period_preferences():
            enabled = [
                subject for subject, var in double_period_vars.items() if var.get()
            ]
            max_per_day = int(max_double_var.get())

            self.double_period_preferences = {
                "enabled": enabled,
                "max_per_day": max_per_day,
            }

            self.update_settings_display()
            self.status_var.set(
                f"✅ Double periods configured: {len(enabled)} subjects"
            )
            dialog.destroy()
            messagebox.showinfo(
                "Success",
                f"Double period preferences saved!\n\n"
                f"Subjects enabled: {len(enabled)}\n"
                f"Max per day: {max_per_day}",
            )

        # Buttons
        btn_frame = tk.Frame(content, bg=self.colors["light"])
        btn_frame.pack(pady=20)

        tk.Button(
            btn_frame,
            text="💾 Save Preferences",
            command=save_double_period_preferences,
            bg=self.colors["success"],
            fg="white",
            font=("Arial", 10, "bold"),
            padx=20,
            pady=8,
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=5)

        tk.Button(
            btn_frame,
            text="❌ Cancel",
            command=dialog.destroy,
            bg=self.colors["danger"],
            fg="white",
            font=("Arial", 10),
            padx=20,
            pady=8,
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=5)

    def set_subject_weights(self):
        """Set weighted probabilities for subjects"""
        # Get all subjects
        all_subjects = set(self.common_subjects)
        for dept_subjects in self.department_specific.values():
            all_subjects.update(dept_subjects)

        if not all_subjects:
            messagebox.showwarning("Warning", "Please set subjects first!")
            return

        dialog = tk.Toplevel(self.root)
        dialog.title("⚖️ Set Subject Weights")
        dialog.configure(bg=self.colors["light"])
        dialog.geometry("700x600")
        dialog.resizable(False, False)
        self.center_dialog(dialog)

        # Header
        header = tk.Frame(dialog, bg=self.colors["accent"], height=60)
        header.pack(fill=tk.X)

        tk.Label(
            header,
            text="⚖️ SUBJECT WEIGHTS CONFIGURATION",
            font=("Arial", 16, "bold"),
            bg=self.colors["accent"],
            fg="white",
        ).pack(pady=15)

        # Content
        content = tk.Frame(dialog, bg=self.colors["light"], padx=30, pady=20)
        content.pack(fill=tk.BOTH, expand=True)

        explanation = """Subject weights determine how often a subject appears in the timetable.

Higher weight = More frequent appearance
Default weight = 1.0"""

        tk.Label(
            content,
            text=explanation,
            font=("Arial", 10),
            bg=self.colors["light"],
            fg=self.colors["dark"],
            wraplength=600,
            justify=tk.LEFT,
        ).pack(pady=(0, 15))

        # Create weight entries for each subject
        weight_vars = {}
        weights_frame = tk.Frame(content, bg=self.colors["light"])
        weights_frame.pack(fill=tk.BOTH, expand=True)

        # Create a canvas with scrollbar
        canvas = tk.Canvas(weights_frame, bg=self.colors["light"], height=300)
        scrollbar = tk.Scrollbar(weights_frame, orient="vertical", command=canvas.yview)
        inner_frame = tk.Frame(canvas, bg=self.colors["light"])

        canvas.create_window((0, 0), window=inner_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        # Header for weight table
        tk.Label(
            inner_frame,
            text="Subject",
            font=("Arial", 10, "bold"),
            bg=self.colors["light"],
            fg=self.colors["dark"],
        ).grid(row=0, column=0, padx=5, pady=5, sticky="w")

        tk.Label(
            inner_frame,
            text="Weight (1.0 - 5.0)",
            font=("Arial", 10, "bold"),
            bg=self.colors["light"],
            fg=self.colors["dark"],
        ).grid(row=0, column=1, padx=5, pady=5)

        for i, subject in enumerate(sorted(all_subjects), start=1):
            tk.Label(
                inner_frame,
                text=subject,
                font=("Arial", 10),
                bg=self.colors["light"],
                fg=self.colors["dark"],
            ).grid(row=i, column=0, padx=5, pady=2, sticky="w")

            var = tk.StringVar(value=str(self.subject_weights.get(subject, 1.0)))
            weight_vars[subject] = var

            spinbox = tk.Spinbox(
                inner_frame,
                from_=0.5,
                to=5.0,
                increment=0.5,
                textvariable=var,
                width=10,
                font=("Arial", 10),
            )
            spinbox.grid(row=i, column=1, padx=5, pady=2)

        # Update scrollregion
        inner_frame.update_idletasks()
        canvas.config(scrollregion=canvas.bbox("all"))

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        def save_subject_weights():
            weights = {}
            for subject, var in weight_vars.items():
                try:
                    weight = float(var.get())
                    if weight > 0:
                        weights[subject] = weight
                except ValueError:
                    continue

            self.subject_weights = weights
            self.update_settings_display()
            self.status_var.set(
                f"✅ Subject weights configured: {len(weights)} subjects"
            )
            dialog.destroy()
            messagebox.showinfo(
                "Success",
                f"Subject weights saved!\n\n"
                f"Subjects weighted: {len(weights)}\n"
                f"Average weight: {sum(weights.values())/len(weights):.2f}",
            )

        # Buttons
        btn_frame = tk.Frame(content, bg=self.colors["light"])
        btn_frame.pack(pady=20)

        tk.Button(
            btn_frame,
            text="💾 Save Weights",
            command=save_subject_weights,
            bg=self.colors["success"],
            fg="white",
            font=("Arial", 10, "bold"),
            padx=20,
            pady=8,
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=5)

        tk.Button(
            btn_frame,
            text="❌ Cancel",
            command=dialog.destroy,
            bg=self.colors["danger"],
            fg="white",
            font=("Arial", 10),
            padx=20,
            pady=8,
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=5)

    def config_manager(self):
        """Load and save configuration"""
        dialog = tk.Toplevel(self.root)
        dialog.title("📈 Configuration Manager")
        dialog.configure(bg=self.colors["light"])
        dialog.geometry("500x400")
        dialog.resizable(False, False)
        self.center_dialog(dialog)

        # Header
        header = tk.Frame(dialog, bg=self.colors["info"], height=60)
        header.pack(fill=tk.X)

        tk.Label(
            header,
            text="📈 CONFIGURATION MANAGER",
            font=("Arial", 16, "bold"),
            bg=self.colors["info"],
            fg="white",
        ).pack(pady=15)

        content = tk.Frame(dialog, bg=self.colors["light"], padx=30, pady=30)
        content.pack(fill=tk.BOTH, expand=True)

        def save_config():
            filename = filedialog.asksaveasfilename(
                defaultextension=".json",
                filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
            )
            if filename:
                config = {
                    "common_subjects": self.common_subjects,
                    "department_specific": self.department_specific,
                    "subject_weights": self.subject_weights,
                    "double_period_preferences": self.double_period_preferences,
                }
                with open(filename, "w") as f:
                    json.dump(config, f, indent=2)
                messagebox.showinfo("Success", f"Configuration saved to {filename}")

        def load_config():
            filename = filedialog.askopenfilename(
                filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
            )
            if filename:
                try:
                    with open(filename, "r") as f:
                        config = json.load(f)
                    self.common_subjects = config.get("common_subjects", [])
                    self.department_specific = config.get("department_specific", {})
                    self.subject_weights = config.get("subject_weights", {})
                    self.double_period_preferences = config.get(
                        "double_period_preferences", {}
                    )
                    self.update_settings_display()
                    messagebox.showinfo("Success", "Configuration loaded successfully!")
                except Exception as e:
                    messagebox.showerror(
                        "Error", f"Failed to load configuration:\n{str(e)}"
                    )

        tk.Button(
            content,
            text="💾 Save Configuration",
            command=save_config,
            bg=self.colors["success"],
            fg="white",
            font=("Arial", 11, "bold"),
            pady=10,
            width=25,
        ).pack(pady=10)

        tk.Button(
            content,
            text="📂 Load Configuration",
            command=load_config,
            bg=self.colors["primary"],
            fg="white",
            font=("Arial", 11, "bold"),
            pady=10,
            width=25,
        ).pack(pady=10)

        tk.Button(
            content,
            text="❌ Close",
            command=dialog.destroy,
            bg=self.colors["danger"],
            fg="white",
            font=("Arial", 11),
            pady=10,
            width=25,
        ).pack(pady=10)


def run_desktop_app():
    """Run the legacy desktop interface."""
    try:
        root = tk.Tk()

        # Try to set icon
        try:
            root.iconbitmap(default="timetable.ico")
        except:
            pass

        app = Timetable(root)

        def on_closing():
            if messagebox.askokcancel("Quit", "Do you want to quit the application?"):
                root.quit()
                root.destroy()

        root.protocol("WM_DELETE_WINDOW", on_closing)
        root.mainloop()

    except Exception as e:
        messagebox.showerror("Fatal Error", f"Application failed to start:\n{str(e)}")
        sys.exit(1)


def main():
    """Serve the browser app, or launch the desktop interface when requested."""
    parser = argparse.ArgumentParser(description="School Timetable Generator")
    parser.add_argument(
        "--desktop",
        action="store_true",
        help="launch the legacy Tkinter desktop interface instead of the web app",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="web server interface (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="web server port (default: 8000; use 0 to select an available port)",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="start the web server without opening a browser",
    )
    args = parser.parse_args()

    if args.desktop:
        run_desktop_app()
        return

    app_directory = Path(__file__).resolve().parent
    handler = partial(SimpleHTTPRequestHandler, directory=str(app_directory))
    server = ThreadingHTTPServer((args.host, args.port), handler)
    address, port = server.server_address[:2]
    display_address = f"[{address}]" if ":" in address else address
    url = f"http://{display_address}:{port}/"

    print(f"Timetable Generator is running at {url}")
    print("Press Ctrl+C to stop the server.")
    if not args.no_browser:
        webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping the timetable web server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
