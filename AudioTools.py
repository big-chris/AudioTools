#!/usr/bin/env python3
"""
AudioTools - YouTube Audio/Video Downloader and Audio Separator
================================================================

Simple GUI for:
1. Downloading audio/video from YouTube using yt-dlp
2. Separating audio tracks using Demucs

Dark themed, minimal interface.
"""

import sys
import os
import subprocess
import threading
from pathlib import Path
import ctypes
import json
import traceback
import datetime
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTabWidget, QPushButton, QLabel, QLineEdit, QTextEdit, QComboBox,
    QFileDialog, QCheckBox, QGroupBox, QProgressBar, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView
)
from PyQt6.QtCore import Qt, pyqtSignal, QObject, QTimer
from PyQt6.QtGui import QFont, QPalette, QColor, QIcon

# Default paths
SCRIPT_DIR = Path(__file__).parent
DEFAULT_DOWNLOAD_PATH = SCRIPT_DIR / "media"
YTDLP_EXE = SCRIPT_DIR / "yt-dlp.exe"
DEMUCS_WRAPPER = SCRIPT_DIR / "demucs_wrapper.py"
ICON_PATH = SCRIPT_DIR / "audiotools_icon.ico"
SETTINGS_FILE = SCRIPT_DIR / "audiotools_settings.json"
CRASH_LOG = SCRIPT_DIR / "audiotools_crash.log"


def log_crash(error_msg, exc_info=None):
    """Log crashes to file for debugging."""
    try:
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(CRASH_LOG, 'a', encoding='utf-8') as f:
            f.write(f"\n{'='*80}\n")
            f.write(f"CRASH at {timestamp}\n")
            f.write(f"{error_msg}\n")
            if exc_info:
                f.write("\nTraceback:\n")
                traceback.print_exception(*exc_info, file=f)
            f.write(f"{'='*80}\n")
        print(f"CRASH LOGGED: {error_msg}")
    except Exception as e:
        print(f"Failed to log crash: {e}")


def load_settings():
    """Load settings from JSON file."""
    if SETTINGS_FILE.exists():
        try:
            with open(SETTINGS_FILE, 'r') as f:
                return json.load(f)
        except:
            pass
    return {}


def save_settings(settings):
    """Save settings to JSON file."""
    try:
        with open(SETTINGS_FILE, 'w') as f:
            json.dump(settings, f, indent=2)
    except:
        pass


def save_folder_setting(key, folder_path):
    """Save a specific folder path to settings."""
    settings = load_settings()
    settings[key] = str(folder_path)
    save_settings(settings)


def load_folder_setting(key, default=None):
    """Load a specific folder path from settings."""
    settings = load_settings()
    return settings.get(key, default or str(DEFAULT_DOWNLOAD_PATH))


class ProcessWorker(QObject):
    """Worker for running subprocess commands without blocking UI."""
    output = pyqtSignal(str)
    finished = pyqtSignal(int)  # exit code

    def __init__(self, command, cwd=None):
        super().__init__()
        self.command = command
        self.cwd = cwd
        self.process = None

    def run(self):
        """Run the command and emit output line by line."""
        try:
            # Set environment to force soundfile backend and avoid torchcodec
            env = os.environ.copy()
            env['TORCHAUDIO_USE_BACKEND_DISPATCHER'] = '0'
            env['TORCHAUDIO_BACKEND'] = 'soundfile'

            self.process = subprocess.Popen(
                self.command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                cwd=self.cwd,
                env=env,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
            )

            for line in iter(self.process.stdout.readline, ''):
                if line:
                    self.output.emit(line.rstrip())

            self.process.wait()
            self.finished.emit(self.process.returncode)

        except Exception as e:
            self.output.emit(f"ERROR: {str(e)}")
            self.finished.emit(1)


class YouTubeDownloaderTab(QWidget):
    """Tab for downloading from YouTube using yt-dlp."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.worker = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(10, 10, 10, 10)

        # === URL Input ===
        url_group = QGroupBox("YouTube URL(s)")
        url_layout = QVBoxLayout()

        self.url_input = QTextEdit()
        self.url_input.setPlaceholderText("Enter YouTube URL(s), one per line...\n\nExamples:\nhttps://www.youtube.com/watch?v=...\nhttps://www.youtube.com/playlist?list=...")
        self.url_input.setMaximumHeight(100)
        url_layout.addWidget(self.url_input)

        url_group.setLayout(url_layout)
        layout.addWidget(url_group)

        # === Download Options ===
        options_group = QGroupBox("Download Options")
        options_layout = QVBoxLayout()

        # Output folder
        folder_row = QHBoxLayout()
        folder_row.addWidget(QLabel("Output Folder:"))
        # Load saved folder path
        saved_folder = load_folder_setting('downloader_output_folder')
        self.folder_input = QLineEdit(saved_folder)
        folder_row.addWidget(self.folder_input)
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self.browse_folder)
        folder_row.addWidget(browse_btn)
        save_btn = QPushButton("💾 Save")
        save_btn.setToolTip("Save this folder as default")
        save_btn.setMaximumWidth(60)
        save_btn.clicked.connect(self.save_folder)
        folder_row.addWidget(save_btn)
        options_layout.addLayout(folder_row)

        # Format selection
        format_row = QHBoxLayout()
        format_row.addWidget(QLabel("Download Type:"))
        self.format_combo = QComboBox()
        self.format_combo.addItems([
            "Audio Only (MP3)",
            "Audio Only (WAV)",
            "Audio Only (FLAC)",
            "Video + Audio (MP4)",
            "Video + Audio (Best Quality)"
        ])
        self.format_combo.currentIndexChanged.connect(self.on_format_changed)
        format_row.addWidget(self.format_combo)
        format_row.addStretch()
        options_layout.addLayout(format_row)

        # Quality selection (for video)
        quality_row = QHBoxLayout()
        self.quality_label = QLabel("Video Quality:")
        quality_row.addWidget(self.quality_label)
        self.quality_combo = QComboBox()
        self.quality_combo.addItems([
            "Best",
            "1080p",
            "720p",
            "480p"
        ])
        quality_row.addWidget(self.quality_combo)
        quality_row.addStretch()
        options_layout.addLayout(quality_row)
        self.quality_label.hide()
        self.quality_combo.hide()

        options_group.setLayout(options_layout)
        layout.addWidget(options_group)

        # === Download Button ===
        button_row = QHBoxLayout()
        self.download_btn = QPushButton("Download")
        self.download_btn.clicked.connect(self.start_download)
        self.download_btn.setMinimumHeight(32)
        button_row.addWidget(self.download_btn)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.cancel_download)
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.setMinimumHeight(32)
        button_row.addWidget(self.cancel_btn)

        open_folder_btn = QPushButton("📁 Open Output Folder")
        open_folder_btn.clicked.connect(self.open_output_folder)
        open_folder_btn.setMinimumHeight(32)
        button_row.addWidget(open_folder_btn)

        layout.addLayout(button_row)

        # === Output Log ===
        log_group = QGroupBox("Download Log")
        log_layout = QVBoxLayout()

        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setFont(QFont("Consolas", 9))
        log_layout.addWidget(self.log_output)

        log_button_row = QHBoxLayout()
        copy_log_btn = QPushButton("Copy Log")
        copy_log_btn.clicked.connect(self.copy_log)
        log_button_row.addWidget(copy_log_btn)

        clear_btn = QPushButton("Clear Log")
        clear_btn.clicked.connect(self.log_output.clear)
        log_button_row.addWidget(clear_btn)

        log_layout.addLayout(log_button_row)

        log_group.setLayout(log_layout)
        layout.addWidget(log_group)

    def copy_log(self):
        """Copy log contents to clipboard."""
        clipboard = QApplication.clipboard()
        clipboard.setText(self.log_output.toPlainText())

    def on_format_changed(self, index):
        """Show/hide video quality options based on format."""
        is_video = index in [3, 4]  # MP4 or Best Quality
        self.quality_label.setVisible(is_video)
        self.quality_combo.setVisible(is_video)

    def browse_folder(self):
        """Browse for output folder."""
        folder = QFileDialog.getExistingDirectory(
            self,
            "Select Download Folder",
            str(self.folder_input.text())
        )
        if folder:
            self.folder_input.setText(folder)

    def save_folder(self):
        """Save the current output folder to settings."""
        folder = self.folder_input.text().strip()
        if folder:
            save_folder_setting('downloader_output_folder', folder)
            self.log_output.append(f"✓ Saved default download folder: {folder}\n")

    def open_output_folder(self):
        """Open the output folder in file explorer."""
        folder = Path(self.folder_input.text())
        if folder.exists():
            os.startfile(str(folder))
        else:
            folder.mkdir(parents=True, exist_ok=True)
            os.startfile(str(folder))

    def start_download(self):
        """Start downloading from YouTube."""
        urls = [line.strip() for line in self.url_input.toPlainText().split('\n') if line.strip()]

        if not urls:
            self.log_output.append("ERROR: No URLs provided")
            return

        if not YTDLP_EXE.exists():
            self.log_output.append(f"ERROR: yt-dlp.exe not found at {YTDLP_EXE}")
            return

        output_folder = Path(self.folder_input.text())
        output_folder.mkdir(parents=True, exist_ok=True)

        # Build yt-dlp command
        cmd = [str(YTDLP_EXE)]

        # Output template
        cmd.extend(['-o', f'{output_folder}/%(title)s.%(ext)s'])

        # Format based on selection
        format_idx = self.format_combo.currentIndex()

        if format_idx == 0:  # MP3
            cmd.extend(['--extract-audio', '--audio-format', 'mp3', '--audio-quality', '0'])
        elif format_idx == 1:  # WAV
            cmd.extend(['--extract-audio', '--audio-format', 'wav'])
        elif format_idx == 2:  # FLAC
            cmd.extend(['--extract-audio', '--audio-format', 'flac'])
        elif format_idx == 3:  # MP4
            quality = self.quality_combo.currentText()
            if quality == "Best":
                cmd.extend(['-f', 'bestvideo+bestaudio', '--merge-output-format', 'mp4'])
            else:
                height = quality.rstrip('p')
                cmd.extend(['-f', f'bestvideo[height<={height}]+bestaudio', '--merge-output-format', 'mp4'])
        elif format_idx == 4:  # Best Quality
            cmd.extend(['-f', 'bestvideo+bestaudio'])

        # Add URLs
        cmd.extend(urls)

        self.log_output.append(f"Command: {' '.join(cmd)}\n")
        self.log_output.append("Starting download...\n")

        # Disable controls
        self.download_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)

        # Run in thread
        self.worker = ProcessWorker(cmd)
        self.worker.output.connect(self.log_output.append)
        self.worker.finished.connect(self.download_finished)

        self.thread = threading.Thread(target=self.worker.run)
        self.thread.start()

    def cancel_download(self):
        """Cancel the current download."""
        if self.worker and self.worker.process:
            self.worker.process.terminate()
            self.log_output.append("\nDownload cancelled by user")

    def download_finished(self, exit_code):
        """Handle download completion."""
        self.download_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)

        if exit_code == 0:
            self.log_output.append("\n✓ Download completed successfully")
        else:
            self.log_output.append(f"\n✗ Download failed with exit code {exit_code}")


class DemucsTab(QWidget):
    """Tab for separating audio using Demucs."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.worker = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(10, 10, 10, 10)

        # === Input Files ===
        input_group = QGroupBox("Input Audio File(s)")
        input_layout = QVBoxLayout()

        file_row = QHBoxLayout()
        self.file_input = QLineEdit()
        self.file_input.setPlaceholderText("Select audio file(s) or folder...")
        file_row.addWidget(self.file_input)

        browse_file_btn = QPushButton("Browse Files...")
        browse_file_btn.clicked.connect(self.browse_files)
        file_row.addWidget(browse_file_btn)

        browse_folder_btn = QPushButton("Browse Folder...")
        browse_folder_btn.clicked.connect(self.browse_folder)
        file_row.addWidget(browse_folder_btn)

        input_layout.addLayout(file_row)
        input_group.setLayout(input_layout)
        layout.addWidget(input_group)

        # === Demucs Options ===
        options_group = QGroupBox("Separation Options")
        options_layout = QVBoxLayout()

        # Output folder
        output_row = QHBoxLayout()
        output_row.addWidget(QLabel("Output Folder:"))
        # Load saved folder path
        saved_output = load_folder_setting('demucs_output_folder', str(DEFAULT_DOWNLOAD_PATH / "separated"))
        self.output_input = QLineEdit(saved_output)
        output_row.addWidget(self.output_input)
        browse_output_btn = QPushButton("Browse...")
        browse_output_btn.clicked.connect(self.browse_output)
        output_row.addWidget(browse_output_btn)
        save_output_btn = QPushButton("💾 Save")
        save_output_btn.setToolTip("Save this folder as default")
        save_output_btn.setMaximumWidth(60)
        save_output_btn.clicked.connect(self.save_output_folder)
        output_row.addWidget(save_output_btn)
        options_layout.addLayout(output_row)

        # Model selection
        model_row = QHBoxLayout()
        model_row.addWidget(QLabel("Model:"))
        self.model_combo = QComboBox()
        self.model_combo.addItems([
            "htdemucs - 4 stems (vocals, drums, bass, other)",
            "htdemucs_ft - 4 stems (fine-tuned, better quality)",
            "htdemucs_6s - 6 stems (vocals, drums, bass, guitar, piano, other)",
            "htdemucs_ft_6s - 6 stems (fine-tuned, best for complex tracks)",
            "mdx_extra - 4 stems (highest quality, slower)",
            "mdx - 4 stems (balanced)",
        ])

        # Load saved model selection
        settings = load_settings()
        saved_model_index = settings.get('demucs_model_index', 0)
        if 0 <= saved_model_index < self.model_combo.count():
            self.model_combo.setCurrentIndex(saved_model_index)

        self.model_combo.currentIndexChanged.connect(self.on_model_changed)
        model_row.addWidget(self.model_combo)
        model_row.addStretch()
        options_layout.addLayout(model_row)

        # Stem info display
        self.stem_label = QLabel("Output: vocals, drums, bass, other (4 stems)")
        self.stem_label.setStyleSheet("color: #4da6ff; font-size: 10px; font-weight: bold;")
        options_layout.addWidget(self.stem_label)

        # Recommendation label
        self.recommendation_label = QLabel("Good for: simple tracks, rock, pop")
        self.recommendation_label.setStyleSheet("color: #888; font-size: 9px; font-style: italic;")
        options_layout.addWidget(self.recommendation_label)

        options_group.setLayout(options_layout)
        layout.addWidget(options_group)

        # === Process Button ===
        button_row = QHBoxLayout()
        self.process_btn = QPushButton("Separate Audio")
        self.process_btn.clicked.connect(self.start_separation)
        self.process_btn.setMinimumHeight(32)
        button_row.addWidget(self.process_btn)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.cancel_separation)
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.setMinimumHeight(32)
        button_row.addWidget(self.cancel_btn)

        open_folder_btn = QPushButton("📁 Open Output Folder")
        open_folder_btn.clicked.connect(self.open_output_folder)
        open_folder_btn.setMinimumHeight(32)
        button_row.addWidget(open_folder_btn)

        layout.addLayout(button_row)

        # === Output Log ===
        log_group = QGroupBox("Processing Log")
        log_layout = QVBoxLayout()

        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setFont(QFont("Consolas", 9))
        log_layout.addWidget(self.log_output)

        log_button_row = QHBoxLayout()
        copy_log_btn = QPushButton("Copy Log")
        copy_log_btn.clicked.connect(self.copy_log)
        log_button_row.addWidget(copy_log_btn)

        clear_btn = QPushButton("Clear Log")
        clear_btn.clicked.connect(self.log_output.clear)
        log_button_row.addWidget(clear_btn)

        log_layout.addLayout(log_button_row)

        log_group.setLayout(log_layout)
        layout.addWidget(log_group)

    def copy_log(self):
        """Copy log contents to clipboard."""
        clipboard = QApplication.clipboard()
        clipboard.setText(self.log_output.toPlainText())

    def on_model_changed(self, index):
        """Update stem info based on selected model."""
        model_info = {
            0: {  # htdemucs
                "stems": "vocals, drums, bass, other (4 stems)",
                "recommendation": "Good for: simple tracks, rock, pop"
            },
            1: {  # htdemucs_ft
                "stems": "vocals, drums, bass, other (4 stems)",
                "recommendation": "Good for: rock, pop, electronic (better quality)"
            },
            2: {  # htdemucs_6s
                "stems": "vocals, drums, bass, guitar, piano, other (6 stems)",
                "recommendation": "Good for: complex tracks with guitar and piano"
            },
            3: {  # htdemucs_ft_6s
                "stems": "vocals, drums, bass, guitar, piano, other (6 stems)",
                "recommendation": "Best for: complex instrumentation, jazz, classical"
            },
            4: {  # mdx_extra
                "stems": "vocals, drums, bass, other (4 stems)",
                "recommendation": "Highest quality but slower processing"
            },
            5: {  # mdx
                "stems": "vocals, drums, bass, other (4 stems)",
                "recommendation": "Balanced quality and speed"
            }
        }

        info = model_info.get(index, model_info[0])
        self.stem_label.setText(f"Output: {info['stems']}")
        self.recommendation_label.setText(info['recommendation'])

        # Save model selection
        settings = load_settings()
        settings['demucs_model_index'] = index
        save_settings(settings)

    def browse_files(self):
        """Browse for input audio files."""
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Select Audio Files",
            str(DEFAULT_DOWNLOAD_PATH),
            "Audio Files (*.mp3 *.wav *.flac *.m4a *.ogg);;All Files (*.*)"
        )
        if files:
            self.file_input.setText(';'.join(files))

    def browse_folder(self):
        """Browse for input folder."""
        folder = QFileDialog.getExistingDirectory(
            self,
            "Select Folder with Audio Files",
            str(DEFAULT_DOWNLOAD_PATH)
        )
        if folder:
            self.file_input.setText(folder)

    def browse_output(self):
        """Browse for output folder."""
        folder = QFileDialog.getExistingDirectory(
            self,
            "Select Output Folder",
            str(self.output_input.text())
        )
        if folder:
            self.output_input.setText(folder)

    def save_output_folder(self):
        """Save the current output folder to settings."""
        folder = self.output_input.text().strip()
        if folder:
            save_folder_setting('demucs_output_folder', folder)
            self.log_output.append(f"✓ Saved default output folder: {folder}\n")

    def open_output_folder(self):
        """Open the output folder in file explorer."""
        folder = Path(self.output_input.text())
        if folder.exists():
            os.startfile(str(folder))
        else:
            folder.mkdir(parents=True, exist_ok=True)
            os.startfile(str(folder))

    def start_separation(self):
        """Start audio separation with Demucs."""
        input_path = self.file_input.text().strip()

        if not input_path:
            self.log_output.append("ERROR: No input files or folder selected")
            return

        output_folder = Path(self.output_input.text())
        output_folder.mkdir(parents=True, exist_ok=True)

        # Get model - extract model name from combo box text
        model_text = self.model_combo.currentText()
        # Extract model name before the " - " separator
        model = model_text.split(' - ')[0]

        # Build demucs command using wrapper to avoid torchcodec issues
        # Use Python script wrapper that disables torchcodec
        wrapper_script = SCRIPT_DIR / 'demucs_wrapper.py'
        cmd = [sys.executable, str(wrapper_script), '-n', model, '-o', str(output_folder), '--float32']

        # Add input files/folder
        if ';' in input_path:
            # Multiple files
            files = input_path.split(';')
            cmd.extend(files)
        else:
            # Single file or folder
            path = Path(input_path)
            if path.is_dir():
                # Process all audio files in folder
                audio_files = []
                for ext in ['*.mp3', '*.wav', '*.flac', '*.m4a', '*.ogg']:
                    audio_files.extend(path.glob(ext))
                if not audio_files:
                    self.log_output.append("ERROR: No audio files found in folder")
                    return
                cmd.extend([str(f) for f in audio_files])
            else:
                cmd.append(str(path))

        self.log_output.append(f"Command: {' '.join(cmd)}\n")
        self.log_output.append("Starting audio separation...\n")
        self.log_output.append("This may take several minutes...\n")

        # Disable controls
        self.process_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)

        # Run in thread
        self.worker = ProcessWorker(cmd)
        self.worker.output.connect(self.log_output.append)
        self.worker.finished.connect(self.separation_finished)

        self.thread = threading.Thread(target=self.worker.run)
        self.thread.start()

    def cancel_separation(self):
        """Cancel the current separation."""
        if self.worker and self.worker.process:
            self.worker.process.terminate()
            self.log_output.append("\nSeparation cancelled by user")

    def separation_finished(self, exit_code):
        """Handle separation completion."""
        self.process_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)

        if exit_code == 0:
            self.log_output.append("\n✓ Audio separation completed successfully")
            self.log_output.append(f"Output saved to: {self.output_input.text()}")
        else:
            self.log_output.append(f"\n✗ Separation failed with exit code {exit_code}")


class YouTubeSearchTab(QWidget):
    """Tab for searching YouTube and sending results to downloader."""

    # Signal to communicate with YouTubeDownloaderTab
    urls_selected = pyqtSignal(list)

    def __init__(self, parent=None, downloader_tab=None, demucs_tab=None):
        super().__init__(parent)
        self.worker = None
        self.search_results = []
        self.downloader_tab = downloader_tab
        self.demucs_tab = demucs_tab
        self.current_operation_row = None
        self.downloaded_file = None
        # Queue system for download operations
        self.operation_queue = []           # List of pending operations
        self.current_operation = None       # Currently processing operation dict
        self.queue_processing = False       # True if queue is being processed
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(10, 10, 10, 10)

        # === Search Input ===
        search_group = QGroupBox("Search YouTube")
        search_layout = QVBoxLayout()

        search_row = QHBoxLayout()
        search_row.addWidget(QLabel("Search:"))

        # Editable combobox for search with history
        self.search_input = QComboBox()
        self.search_input.setEditable(True)
        self.search_input.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.search_input.lineEdit().setPlaceholderText("Enter artist, song, or keywords (dropdown shows recent searches)...")
        self.search_input.lineEdit().returnPressed.connect(self.start_search)
        self.search_input.setMaxCount(10)  # Keep last 10 searches
        self.search_input.setMinimumWidth(300)
        self.search_input.setToolTip("Type to search or click the dropdown arrow on the right to see recent searches")

        # Load search history
        self.load_search_history()

        search_row.addWidget(self.search_input)

        # Clear history button with text
        clear_history_btn = QPushButton("Clear History")
        clear_history_btn.setMaximumWidth(100)
        clear_history_btn.setToolTip("Clear all search history")
        clear_history_btn.clicked.connect(self.clear_search_history)
        search_row.addWidget(clear_history_btn)

        self.results_count_combo = QComboBox()
        self.results_count_combo.addItems(["10 results", "20 results", "30 results"])
        search_row.addWidget(self.results_count_combo)

        self.search_btn = QPushButton("Search")
        self.search_btn.clicked.connect(self.start_search)
        self.search_btn.setMinimumHeight(32)
        search_row.addWidget(self.search_btn)

        search_layout.addLayout(search_row)
        search_group.setLayout(search_layout)
        layout.addWidget(search_group)

        # === Results Table ===
        results_group = QGroupBox("Search Results")
        results_layout = QVBoxLayout()

        self.results_table = QTableWidget()
        self.results_table.setColumnCount(7)
        self.results_table.setHorizontalHeaderLabels(["Title", "Channel", "Duration", "URL", "Copy", "Download", "Split"])
        self.results_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.results_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.results_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.results_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.results_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.results_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.results_table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        self.results_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.results_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.results_table.setAlternatingRowColors(True)
        results_layout.addWidget(self.results_table)

        # Action buttons
        action_row = QHBoxLayout()

        select_all_btn = QPushButton("Select All")
        select_all_btn.clicked.connect(self.select_all)
        action_row.addWidget(select_all_btn)

        deselect_all_btn = QPushButton("Deselect All")
        deselect_all_btn.clicked.connect(self.deselect_all)
        action_row.addWidget(deselect_all_btn)

        action_row.addStretch()

        copy_urls_btn = QPushButton("Copy URLs")
        copy_urls_btn.clicked.connect(self.copy_urls)
        action_row.addWidget(copy_urls_btn)

        self.send_btn = QPushButton("Send to Downloader →")
        self.send_btn.clicked.connect(self.send_to_downloader)
        self.send_btn.setMinimumHeight(32)
        action_row.addWidget(self.send_btn)

        results_layout.addLayout(action_row)
        results_group.setLayout(results_layout)
        layout.addWidget(results_group)

        # === Status Label ===
        self.status_label = QLabel("Enter search terms and click Search")
        self.status_label.setStyleSheet("color: #888; font-style: italic;")
        layout.addWidget(self.status_label)

    def start_search(self):
        """Start YouTube search."""
        query = self.search_input.currentText().strip()
        if not query:
            self.status_label.setText("Error: Please enter search terms")
            self.status_label.setStyleSheet("color: #ff4444;")
            return

        # Add to search history
        self.add_to_search_history(query)

        # Get result count
        count_text = self.results_count_combo.currentText()
        count = int(count_text.split()[0])

        self.search_btn.setEnabled(False)
        self.status_label.setText(f"Searching for: {query}...")
        self.status_label.setStyleSheet("color: #4da6ff;")

        # Build search command
        search_query = f"ytsearch{count}:{query}"
        cmd = [str(YTDLP_EXE), '--dump-json', '--skip-download', '--flat-playlist', search_query]

        # Run search in thread
        self.worker = ProcessWorker(cmd)
        self.worker.output.connect(self.process_search_line)
        self.worker.finished.connect(self.search_finished)

        self.search_results = []
        self.results_table.setRowCount(0)

        self.thread = threading.Thread(target=self.worker.run)
        self.thread.start()

    def process_search_line(self, line):
        """Process a single line of JSON output from search."""
        try:
            data = json.loads(line)
            video_id = data.get('id', '')
            title = data.get('title', 'Unknown')
            channel = data.get('channel', data.get('uploader', 'Unknown'))
            duration = data.get('duration', 0)

            # Format duration as MM:SS
            if duration:
                mins = int(duration // 60)
                secs = int(duration % 60)
                duration_str = f"{mins}:{secs:02d}"
            else:
                duration_str = "Live/Unknown"

            url = f"https://www.youtube.com/watch?v={video_id}"

            result = {
                'title': title,
                'channel': channel,
                'duration_str': duration_str,
                'url': url
            }
            self.search_results.append(result)

            # Add to table
            row = self.results_table.rowCount()
            self.results_table.insertRow(row)

            # Title
            self.results_table.setItem(row, 0, QTableWidgetItem(title))

            # Channel
            self.results_table.setItem(row, 1, QTableWidgetItem(channel))

            # Duration
            self.results_table.setItem(row, 2, QTableWidgetItem(duration_str))

            # URL
            self.results_table.setItem(row, 3, QTableWidgetItem(url))

            # Copy button
            copy_btn = QPushButton("📋")
            copy_btn.setMaximumWidth(40)
            copy_btn.setToolTip("Copy URL to clipboard")
            copy_btn.clicked.connect(lambda checked, u=url: self.copy_single_url(u))
            copy_btn_widget = QWidget()
            copy_btn_layout = QHBoxLayout(copy_btn_widget)
            copy_btn_layout.addWidget(copy_btn)
            copy_btn_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            copy_btn_layout.setContentsMargins(0, 0, 0, 0)
            self.results_table.setCellWidget(row, 4, copy_btn_widget)

            # Download button
            download_btn = QPushButton("📥")
            download_btn.setMaximumWidth(40)
            download_btn.setToolTip("Download video")
            download_btn.clicked.connect(lambda checked, u=url, r=row: self.download_single_video(u, r))
            download_btn_widget = QWidget()
            download_btn_layout = QHBoxLayout(download_btn_widget)
            download_btn_layout.addWidget(download_btn)
            download_btn_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            download_btn_layout.setContentsMargins(0, 0, 0, 0)
            self.results_table.setCellWidget(row, 5, download_btn_widget)

            # Download & Split button
            split_btn = QPushButton("🎵")
            split_btn.setMaximumWidth(40)
            split_btn.setToolTip("Download and split audio")
            split_btn.clicked.connect(lambda checked, u=url, r=row: self.download_and_split(u, r))
            split_btn_widget = QWidget()
            split_btn_layout = QHBoxLayout(split_btn_widget)
            split_btn_layout.addWidget(split_btn)
            split_btn_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            split_btn_layout.setContentsMargins(0, 0, 0, 0)
            self.results_table.setCellWidget(row, 6, split_btn_widget)

        except json.JSONDecodeError:
            pass  # Ignore non-JSON lines (warnings, etc.)

    def search_finished(self, exit_code):
        """Handle search completion."""
        self.search_btn.setEnabled(True)
        if exit_code == 0 and self.search_results:
            self.status_label.setText(f"Found {len(self.search_results)} result(s)")
            self.status_label.setStyleSheet("color: #90ee90;")
        elif self.search_results:
            self.status_label.setText(f"Search completed with some results ({len(self.search_results)})")
            self.status_label.setStyleSheet("color: #ffa500;")
        else:
            self.status_label.setText("No results found")
            self.status_label.setStyleSheet("color: #ff4444;")

    def select_all(self):
        """Select all result checkboxes."""
        for row in range(self.results_table.rowCount()):
            checkbox_widget = self.results_table.cellWidget(row, 0)
            checkbox = checkbox_widget.findChild(QCheckBox)
            if checkbox:
                checkbox.setChecked(True)

    def deselect_all(self):
        """Deselect all result checkboxes."""
        for row in range(self.results_table.rowCount()):
            checkbox_widget = self.results_table.cellWidget(row, 0)
            checkbox = checkbox_widget.findChild(QCheckBox)
            if checkbox:
                checkbox.setChecked(False)

    def get_selected_urls(self):
        """Get list of selected URLs."""
        urls = []
        for row in range(self.results_table.rowCount()):
            checkbox_widget = self.results_table.cellWidget(row, 0)
            checkbox = checkbox_widget.findChild(QCheckBox)
            if checkbox and checkbox.isChecked():
                url = self.results_table.item(row, 4).text()
                urls.append(url)
        return urls

    def copy_single_url(self, url):
        """Copy a single URL to clipboard."""
        clipboard = QApplication.clipboard()
        clipboard.setText(url)
        self.status_label.setText(f"Copied URL to clipboard")
        self.status_label.setStyleSheet("color: #90ee90;")

    def copy_urls(self):
        """Copy selected URLs to clipboard."""
        urls = self.get_selected_urls()
        if urls:
            clipboard = QApplication.clipboard()
            clipboard.setText('\n'.join(urls))
            self.status_label.setText(f"Copied {len(urls)} URL(s) to clipboard")
            self.status_label.setStyleSheet("color: #90ee90;")
        else:
            self.status_label.setText("No results selected")
            self.status_label.setStyleSheet("color: #ffa500;")

    def send_to_downloader(self):
        """Emit signal with selected URLs."""
        urls = self.get_selected_urls()
        if urls:
            self.urls_selected.emit(urls)
            self.status_label.setText(f"Sent {len(urls)} URL(s) to downloader")
            self.status_label.setStyleSheet("color: #90ee90;")
        else:
            self.status_label.setText("No results selected")
            self.status_label.setStyleSheet("color: #ffa500;")

    def download_single_video(self, url, row):
        """Download a single video using downloader tab settings."""
        if not self.downloader_tab:
            self.status_label.setText("Error: Downloader tab not available")
            self.status_label.setStyleSheet("color: #ff4444;")
            return

        if not YTDLP_EXE.exists():
            self.status_label.setText(f"Error: yt-dlp.exe not found")
            self.status_label.setStyleSheet("color: #ff4444;")
            return

        # Create operation and add to queue
        operation = {
            'type': 'download',
            'url': url,
            'row': row,
            'format_idx': self.downloader_tab.format_combo.currentIndex(),
            'quality': self.downloader_tab.quality_combo.currentText()
        }
        self.add_to_queue(operation)

    def download_and_split(self, url, row):
        """Download a video and then split it with Demucs."""
        try:
            if not self.downloader_tab or not self.demucs_tab:
                self.status_label.setText("Error: Required tabs not available")
                self.status_label.setStyleSheet("color: #ff4444;")
                return

            if not YTDLP_EXE.exists():
                self.status_label.setText(f"Error: yt-dlp.exe not found")
                self.status_label.setStyleSheet("color: #ff4444;")
                return

            # Create operation and add to queue
            operation = {
                'type': 'download_and_split',
                'url': url,
                'row': row,
                'format_idx': self.downloader_tab.format_combo.currentIndex(),
                'quality': self.downloader_tab.quality_combo.currentText()
            }
            self.add_to_queue(operation)
        except Exception as e:
            log_crash(f"Exception in download_and_split: {e}", sys.exc_info())
            self.status_label.setText(f"Error: {str(e)}")
            self.status_label.setStyleSheet("color: #ff4444;")

    def add_to_queue(self, operation):
        """Add an operation to the queue and start processing if not already running."""
        self.operation_queue.append(operation)

        # Update status
        queue_size = len(self.operation_queue)
        if self.queue_processing:
            self.status_label.setText(f"Operation queued ({queue_size} in queue)")
            self.status_label.setStyleSheet("color: #90ee90;")
        else:
            self.status_label.setText(f"Starting operation...")
            self.status_label.setStyleSheet("color: #4da6ff;")

        # Start processing if not already running
        if not self.queue_processing:
            self.process_next_in_queue()

    def process_next_in_queue(self):
        """Process the next operation in the queue."""
        if not self.operation_queue:
            # Queue is empty
            self.queue_processing = False
            self.current_operation = None
            self.current_operation_row = None
            self.enable_all_action_buttons()
            self.status_label.setText("All operations completed")
            self.status_label.setStyleSheet("color: #90ee90;")
            return

        # Mark queue as active
        self.queue_processing = True

        # Get next operation
        self.current_operation = self.operation_queue.pop(0)
        self.current_operation_row = self.current_operation['row']

        # Update status
        queue_remaining = len(self.operation_queue)
        operation_type = self.current_operation['type']

        if queue_remaining > 0:
            status_text = f"Processing {operation_type} ({queue_remaining} remaining in queue)..."
        else:
            status_text = f"Processing {operation_type}..."

        self.status_label.setText(status_text)
        self.status_label.setStyleSheet("color: #4da6ff;")

        # Disable buttons during operation
        self.disable_all_action_buttons()

        # Execute the operation
        if operation_type == 'download':
            self._execute_download(self.current_operation)
        elif operation_type == 'download_and_split':
            self._execute_download_and_split(self.current_operation)

    def _execute_download(self, operation):
        """Execute a download operation from the queue."""
        url = operation['url']
        row = operation['row']
        format_idx = operation['format_idx']
        quality = operation['quality']

        # Get settings from downloader tab
        output_folder = Path(self.downloader_tab.folder_input.text())
        output_folder.mkdir(parents=True, exist_ok=True)

        # Build command using downloader settings
        cmd = [str(YTDLP_EXE)]
        cmd.extend(['-o', f'{output_folder}/%(title)s.%(ext)s'])

        # Add --print to get the final filename
        cmd.extend(['--print', 'after_move:filepath'])

        # Format based on downloader selection
        if format_idx == 0:  # MP3
            cmd.extend(['--extract-audio', '--audio-format', 'mp3', '--audio-quality', '0'])
        elif format_idx == 1:  # WAV
            cmd.extend(['--extract-audio', '--audio-format', 'wav'])
        elif format_idx == 2:  # FLAC
            cmd.extend(['--extract-audio', '--audio-format', 'flac'])
        elif format_idx == 3:  # MP4
            if quality == "Best":
                cmd.extend(['-f', 'bestvideo+bestaudio', '--merge-output-format', 'mp4'])
            else:
                height = quality.rstrip('p')
                cmd.extend(['-f', f'bestvideo[height<={height}]+bestaudio', '--merge-output-format', 'mp4'])
        elif format_idx == 4:  # Best Quality
            cmd.extend(['-f', 'bestvideo+bestaudio'])

        cmd.append(url)

        title = self.results_table.item(row, 0).text()
        self.status_label.setText(f"Downloading: {title}...")
        self.status_label.setStyleSheet("color: #4da6ff;")

        # Run download
        self.worker = ProcessWorker(cmd)
        self.worker.output.connect(self.on_download_output)
        self.worker.finished.connect(self.on_download_finished)

        self.thread = threading.Thread(target=self.worker.run)
        self.thread.start()

    def _execute_download_and_split(self, operation):
        """Execute a download and split operation from the queue."""
        url = operation['url']
        row = operation['row']

        print(f"\nDEBUG: Starting download_and_split for row {row}")

        # Reset downloaded file tracker
        self.downloaded_file = None

        # Get download settings
        output_folder = Path(self.downloader_tab.folder_input.text())
        output_folder.mkdir(parents=True, exist_ok=True)

        # Build download command - use WAV for best quality for splitting
        cmd = [str(YTDLP_EXE)]
        cmd.extend(['-o', f'{output_folder}/%(title)s.%(ext)s'])
        cmd.extend(['--print', 'after_move:filepath'])
        cmd.extend(['--extract-audio', '--audio-format', 'wav'])
        cmd.append(url)

        title = self.results_table.item(row, 0).text()
        self.status_label.setText(f"Downloading for split: {title}...")
        self.status_label.setStyleSheet("color: #4da6ff;")

        print(f"DEBUG: Download command: {' '.join(cmd)}")

        # Run download - will trigger on_download_for_split_finished when done
        self.worker = ProcessWorker(cmd)
        self.worker.output.connect(self.on_download_for_split_output)
        self.worker.finished.connect(self.on_download_for_split_finished)

        self.thread = threading.Thread(target=self.worker.run)
        self.thread.start()

    def _download_and_split_impl(self, url, row):
        """Implementation of download and split - wrapped for crash protection."""
        print(f"\nDEBUG: Starting download_and_split for row {row}")

        if not self.downloader_tab or not self.demucs_tab:
            print(f"DEBUG: ERROR - Missing tabs (downloader: {self.downloader_tab}, demucs: {self.demucs_tab})")
            self.status_label.setText("Error: Required tabs not available")
            self.status_label.setStyleSheet("color: #ff4444;")
            return

        if self.current_operation_row is not None:
            print(f"DEBUG: ERROR - Operation already in progress (row {self.current_operation_row})")
            self.status_label.setText("Error: Another operation is in progress")
            self.status_label.setStyleSheet("color: #ff4444;")
            return

        if not YTDLP_EXE.exists():
            print(f"DEBUG: ERROR - yt-dlp.exe not found at {YTDLP_EXE}")
            self.status_label.setText(f"Error: yt-dlp.exe not found")
            self.status_label.setStyleSheet("color: #ff4444;")
            return

        self.current_operation_row = row
        self.downloaded_file = None
        self.disable_all_action_buttons()

        # Get settings from downloader tab
        output_folder = Path(self.downloader_tab.folder_input.text())
        print(f"DEBUG: Output folder: {output_folder}")
        output_folder.mkdir(parents=True, exist_ok=True)

        # Build command - force audio format for Demucs compatibility
        cmd = [str(YTDLP_EXE)]
        cmd.extend(['-o', f'{output_folder}/%(title)s.%(ext)s'])
        cmd.extend(['--print', 'after_move:filepath'])

        # Use WAV or FLAC for best Demucs compatibility
        format_idx = self.downloader_tab.format_combo.currentIndex()
        print(f"DEBUG: Format index from downloader tab: {format_idx}")

        if format_idx in [1, 2]:  # WAV or FLAC
            if format_idx == 1:
                cmd.extend(['--extract-audio', '--audio-format', 'wav'])
                print(f"DEBUG: Using WAV format")
            else:
                cmd.extend(['--extract-audio', '--audio-format', 'flac'])
                print(f"DEBUG: Using FLAC format")
        else:
            # Default to WAV for other formats
            cmd.extend(['--extract-audio', '--audio-format', 'wav'])
            print(f"DEBUG: Defaulting to WAV format")

        cmd.append(url)

        print(f"DEBUG: Command: {' '.join(cmd)}")

        title = self.results_table.item(row, 0).text()
        self.status_label.setText(f"Downloading for split: {title}...")
        self.status_label.setStyleSheet("color: #4da6ff;")

        # Run download
        self.worker = ProcessWorker(cmd)
        self.worker.output.connect(self.on_download_for_split_output)
        self.worker.finished.connect(self.on_download_for_split_finished)

        self.thread = threading.Thread(target=self.worker.run)
        self.thread.start()

    def on_download_output(self, line):
        """Handle download output - capture filename."""
        line_stripped = line.strip()
        # Look for the filepath printed by --print after_move:filepath
        if line_stripped and not line_stripped.startswith('['):
            # Check if it looks like a file path
            if ('\\' in line_stripped or '/' in line_stripped) and '.' in line_stripped:
                potential_path = Path(line_stripped)
                self.downloaded_file = potential_path

    def on_download_finished(self, exit_code):
        """Handle download completion."""
        if exit_code == 0:
            self.status_label.setText(f"Download completed")
            self.status_label.setStyleSheet("color: #90ee90;")
        else:
            self.status_label.setText(f"Download failed")
            self.status_label.setStyleSheet("color: #ff4444;")

        # Process next operation in queue
        self.process_next_in_queue()

    def on_download_for_split_output(self, line):
        """Handle download output for split operation - capture filename."""
        try:
            line_stripped = line.strip() if line else ""

            # Look for the filepath printed by --print after_move:filepath
            # This will be a line without brackets that looks like a file path
            if line_stripped and not line_stripped.startswith('['):
                # Check if it looks like a file path (contains path separator or file extension)
                if ('\\' in line_stripped or '/' in line_stripped) and '.' in line_stripped:
                    potential_path = Path(line_stripped)
                    # Store it - we'll verify existence later
                    self.downloaded_file = potential_path
                    print(f"DEBUG: Captured file: {potential_path}")
        except Exception as e:
            print(f"DEBUG: Error capturing file: {e}")

    def on_download_for_split_finished(self, exit_code):
        """Handle download completion and start Demucs separation."""
        print(f"DEBUG: Download finished with exit code {exit_code}")
        print(f"DEBUG: Downloaded file: {self.downloaded_file}")

        if exit_code != 0:
            self.status_label.setText(f"Download failed (exit code {exit_code}), split cancelled")
            self.status_label.setStyleSheet("color: #ff4444;")
            self.current_operation_row = None
            self.enable_all_action_buttons()
            return

        # Wait a moment for file to be fully written
        import time
        time.sleep(0.5)

        if not self.downloaded_file:
            self.status_label.setText(f"Could not detect downloaded file path")
            self.status_label.setStyleSheet("color: #ff4444;")
            print(f"DEBUG: File path was None")
            self.current_operation_row = None
            self.enable_all_action_buttons()
            return

        print(f"DEBUG: Checking if file exists: {self.downloaded_file}")
        if not self.downloaded_file.exists():
            self.status_label.setText(f"Downloaded file not found: {self.downloaded_file.name}")
            self.status_label.setStyleSheet("color: #ff4444;")
            print(f"DEBUG: File does not exist at: {self.downloaded_file}")
            self.current_operation_row = None
            self.enable_all_action_buttons()
            return

        print(f"DEBUG: File found! Starting Demucs...")

        # Start Demucs separation
        self.status_label.setText("Download complete - starting audio separation (this may take several minutes)...")
        self.status_label.setStyleSheet("color: #4da6ff;")

        try:
            # Get Demucs settings
            output_folder = Path(self.demucs_tab.output_input.text())
            output_folder.mkdir(parents=True, exist_ok=True)

            # Get model - extract model name from combo box text
            model_text = self.demucs_tab.model_combo.currentText()
            model = model_text.split(' - ')[0]

            # Build Demucs command - match DemucsTab pattern
            cmd = [sys.executable, str(DEMUCS_WRAPPER), '-n', model, '-o', str(output_folder), '--float32']
            cmd.append(str(self.downloaded_file))
            print(f"DEBUG: Demucs command: {' '.join(cmd)}")

            # Run Demucs
            self.worker = ProcessWorker(cmd)
            self.worker.output.connect(self.on_demucs_output)
            self.worker.finished.connect(self.on_split_finished)

            self.thread = threading.Thread(target=self.worker.run)
            self.thread.start()

        except Exception as e:
            error_msg = f"DEBUG: EXCEPTION in Demucs startup: {type(e).__name__}: {str(e)}"
            print(error_msg.encode('ascii', 'replace').decode('ascii'))
            import traceback
            traceback.print_exc()
            self.status_label.setText(f"Error starting split: {str(e)}")
            self.status_label.setStyleSheet("color: #ff4444;")
            self.current_operation_row = None
            self.enable_all_action_buttons()

    def on_demucs_output(self, line):
        """Handle Demucs output - update status with key progress indicators."""
        try:
            line_stripped = line.strip() if line else ""

            # Update status for key progress indicators
            if "Separating" in line_stripped or "Processing" in line_stripped:
                self.status_label.setText("Separating audio (please wait, this may take several minutes)...")
                self.status_label.setStyleSheet("color: #4da6ff;")
            elif "100%" in line_stripped or "Done" in line_stripped:
                self.status_label.setText("Finalizing separation...")
                self.status_label.setStyleSheet("color: #4da6ff;")
            # Print to console for debugging (won't crash on Windows)
            print(f"DEMUCS: {line_stripped}")
        except Exception as e:
            # Silently ignore - don't let output handling crash the process
            print(f"DEBUG: Error in on_demucs_output: {e}")

    def on_split_finished(self, exit_code):
        """Handle Demucs split completion."""
        print(f"DEBUG: Split finished with exit code {exit_code}")

        try:
            if exit_code == 0:
                self.status_label.setText(f"Download and split completed")
                self.status_label.setStyleSheet("color: #90ee90;")
            else:
                self.status_label.setText(f"Split failed (exit code {exit_code})")
                self.status_label.setStyleSheet("color: #ff4444;")
        except Exception as e:
            print(f"DEBUG: Exception in on_split_finished: {e}")

        self.downloaded_file = None

        # Process next operation in queue
        self.process_next_in_queue()

    def disable_all_action_buttons(self):
        """Disable all action buttons in the table."""
        try:
            for row in range(self.results_table.rowCount()):
                for col in [5, 6]:  # Download and Split columns
                    widget = self.results_table.cellWidget(row, col)
                    if widget:
                        btn = widget.findChild(QPushButton)
                        if btn:
                            btn.setEnabled(False)
        except Exception as e:
            print(f"Error disabling buttons: {e}")

    def enable_all_action_buttons(self):
        """Enable all action buttons in the table."""
        try:
            for row in range(self.results_table.rowCount()):
                for col in [5, 6]:  # Download and Split columns
                    widget = self.results_table.cellWidget(row, col)
                    if widget:
                        btn = widget.findChild(QPushButton)
                        if btn:
                            btn.setEnabled(True)
        except Exception as e:
            print(f"Error enabling buttons: {e}")

    def load_search_history(self):
        """Load search history from settings."""
        settings = load_settings()
        history = settings.get('youtube_search_history', [])

        # Add to combobox in reverse order (most recent first)
        for search_term in reversed(history):
            self.search_input.addItem(search_term)

    def add_to_search_history(self, query):
        """Add a search query to history."""
        # Check if already in combobox
        index = self.search_input.findText(query)
        if index >= 0:
            # Remove it so we can add it at the top
            self.search_input.removeItem(index)

        # Insert at top (position 0)
        self.search_input.insertItem(0, query)

        # Set as current item
        self.search_input.setCurrentIndex(0)

        # Save to settings
        self.save_search_history()

    def save_search_history(self):
        """Save search history to settings."""
        # Get all items from combobox
        history = []
        for i in range(self.search_input.count()):
            history.append(self.search_input.itemText(i))

        # Save to settings
        settings = load_settings()
        settings['youtube_search_history'] = history[:10]  # Keep only last 10
        save_settings(settings)

    def clear_search_history(self):
        """Clear all search history."""
        self.search_input.clear()

        # Clear from settings
        settings = load_settings()
        settings['youtube_search_history'] = []
        save_settings(settings)

        self.status_label.setText("Search history cleared")
        self.status_label.setStyleSheet("color: #90ee90;")


class AudioConverterTab(QWidget):
    """Tab for converting audio files between formats."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.worker = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(10, 10, 10, 10)

        # === Input Files ===
        input_group = QGroupBox("Input Audio Files")
        input_layout = QVBoxLayout()

        file_row = QHBoxLayout()
        file_row.addWidget(QLabel("Files:"))
        self.file_input = QLineEdit()
        self.file_input.setPlaceholderText("Select audio files to convert...")
        file_row.addWidget(self.file_input)

        browse_file_btn = QPushButton("Browse Files...")
        browse_file_btn.clicked.connect(self.browse_files)
        file_row.addWidget(browse_file_btn)

        browse_folder_btn = QPushButton("Browse Folder...")
        browse_folder_btn.clicked.connect(self.browse_folder)
        file_row.addWidget(browse_folder_btn)

        input_layout.addLayout(file_row)
        input_group.setLayout(input_layout)
        layout.addWidget(input_group)

        # === Conversion Options ===
        options_group = QGroupBox("Conversion Options")
        options_layout = QVBoxLayout()

        # Output format
        format_row = QHBoxLayout()
        format_row.addWidget(QLabel("Output Format:"))
        self.format_combo = QComboBox()
        self.format_combo.addItems([
            "MP3 (320 kbps)",
            "MP3 (192 kbps)",
            "MP3 (128 kbps)",
            "WAV (Lossless)",
            "FLAC (Lossless)",
            "AAC (256 kbps)",
            "OGG Vorbis (192 kbps)",
        ])
        format_row.addWidget(self.format_combo)
        format_row.addStretch()
        options_layout.addLayout(format_row)

        # Output folder
        output_row = QHBoxLayout()
        output_row.addWidget(QLabel("Output Folder:"))
        # Load saved folder path
        saved_output = load_folder_setting('converter_output_folder', str(DEFAULT_DOWNLOAD_PATH / "converted"))
        self.output_input = QLineEdit(saved_output)
        output_row.addWidget(self.output_input)
        browse_output_btn = QPushButton("Browse...")
        browse_output_btn.clicked.connect(self.browse_output)
        output_row.addWidget(browse_output_btn)
        save_output_btn = QPushButton("💾 Save")
        save_output_btn.setToolTip("Save this folder as default")
        save_output_btn.setMaximumWidth(60)
        save_output_btn.clicked.connect(self.save_output_folder)
        output_row.addWidget(save_output_btn)
        options_layout.addLayout(output_row)

        options_group.setLayout(options_layout)
        layout.addWidget(options_group)

        # === Convert Button ===
        button_row = QHBoxLayout()
        self.convert_btn = QPushButton("Convert")
        self.convert_btn.clicked.connect(self.start_conversion)
        self.convert_btn.setMinimumHeight(32)
        button_row.addWidget(self.convert_btn)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.cancel_conversion)
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.setMinimumHeight(32)
        button_row.addWidget(self.cancel_btn)

        open_folder_btn = QPushButton("📁 Open Output Folder")
        open_folder_btn.clicked.connect(self.open_output_folder)
        open_folder_btn.setMinimumHeight(32)
        button_row.addWidget(open_folder_btn)

        layout.addLayout(button_row)

        # === Output Log ===
        log_group = QGroupBox("Conversion Log")
        log_layout = QVBoxLayout()

        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setFont(QFont("Consolas", 9))
        log_layout.addWidget(self.log_output)

        log_button_row = QHBoxLayout()
        copy_log_btn = QPushButton("Copy Log")
        copy_log_btn.clicked.connect(self.copy_log)
        log_button_row.addWidget(copy_log_btn)

        clear_btn = QPushButton("Clear Log")
        clear_btn.clicked.connect(self.log_output.clear)
        log_button_row.addWidget(clear_btn)

        log_layout.addLayout(log_button_row)

        log_group.setLayout(log_layout)
        layout.addWidget(log_group)

    def copy_log(self):
        """Copy log contents to clipboard."""
        clipboard = QApplication.clipboard()
        clipboard.setText(self.log_output.toPlainText())

    def browse_files(self):
        """Browse for input audio files."""
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Select Audio Files",
            str(DEFAULT_DOWNLOAD_PATH),
            "Audio Files (*.webm *.mp3 *.wav *.flac *.m4a *.aac *.ogg *.wma *.opus);;All Files (*.*)"
        )
        if files:
            self.file_input.setText(';'.join(files))

    def browse_folder(self):
        """Browse for input folder."""
        folder = QFileDialog.getExistingDirectory(
            self,
            "Select Folder with Audio Files",
            str(DEFAULT_DOWNLOAD_PATH)
        )
        if folder:
            self.file_input.setText(folder)

    def browse_output(self):
        """Browse for output folder."""
        folder = QFileDialog.getExistingDirectory(
            self,
            "Select Output Folder",
            str(self.output_input.text())
        )
        if folder:
            self.output_input.setText(folder)

    def save_output_folder(self):
        """Save the current output folder to settings."""
        folder = self.output_input.text().strip()
        if folder:
            save_folder_setting('converter_output_folder', folder)
            self.log_output.append(f"✓ Saved default output folder: {folder}\n")

    def open_output_folder(self):
        """Open the output folder in file explorer."""
        folder = Path(self.output_input.text())
        if folder.exists():
            os.startfile(str(folder))
        else:
            folder.mkdir(parents=True, exist_ok=True)
            os.startfile(str(folder))

    def start_conversion(self):
        """Start audio conversion with ffmpeg."""
        input_path = self.file_input.text().strip()

        if not input_path:
            self.log_output.append("ERROR: No input files or folder selected")
            return

        output_folder = Path(self.output_input.text())
        output_folder.mkdir(parents=True, exist_ok=True)

        # Get format settings
        format_text = self.format_combo.currentText()
        if "MP3 (320" in format_text:
            ext, codec, bitrate = "mp3", "libmp3lame", "320k"
        elif "MP3 (192" in format_text:
            ext, codec, bitrate = "mp3", "libmp3lame", "192k"
        elif "MP3 (128" in format_text:
            ext, codec, bitrate = "mp3", "libmp3lame", "128k"
        elif "WAV" in format_text:
            ext, codec, bitrate = "wav", "pcm_s16le", None
        elif "FLAC" in format_text:
            ext, codec, bitrate = "flac", "flac", None
        elif "AAC" in format_text:
            ext, codec, bitrate = "m4a", "aac", "256k"
        elif "OGG" in format_text:
            ext, codec, bitrate = "ogg", "libvorbis", "192k"
        else:
            ext, codec, bitrate = "mp3", "libmp3lame", "192k"

        # Get list of files to convert
        files = []
        if ';' in input_path:
            # Multiple files selected
            files = [Path(f) for f in input_path.split(';') if Path(f).exists()]
        else:
            # Single file or folder
            path = Path(input_path)
            if path.is_dir():
                # Process all audio files in folder
                for pattern in ['*.webm', '*.mp3', '*.wav', '*.flac', '*.m4a', '*.aac', '*.ogg', '*.wma', '*.opus']:
                    files.extend(path.glob(pattern))
            elif path.exists():
                files = [path]

        if not files:
            self.log_output.append("ERROR: No audio files found")
            return

        self.log_output.append(f"Converting {len(files)} file(s) to {ext.upper()}...")
        self.log_output.append(f"Output folder: {output_folder}\n")

        # Disable controls
        self.convert_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)

        # Build batch conversion script
        commands = []
        for file in files:
            output_file = output_folder / f"{file.stem}.{ext}"
            cmd = ['ffmpeg', '-i', str(file), '-y']  # -y to overwrite

            if codec:
                cmd.extend(['-codec:a', codec])
            if bitrate:
                cmd.extend(['-b:a', bitrate])

            cmd.append(str(output_file))
            commands.append(cmd)

        # Run conversions sequentially
        self.run_conversion_batch(commands, files)

    def run_conversion_batch(self, commands, files):
        """Run batch conversion."""
        self.current_commands = commands
        self.current_files = files
        self.current_index = 0
        self.run_next_conversion()

    def run_next_conversion(self):
        """Run the next conversion in the batch."""
        if self.current_index >= len(self.current_commands):
            # All done
            self.conversion_finished(0)
            return

        cmd = self.current_commands[self.current_index]
        file = self.current_files[self.current_index]

        self.log_output.append(f"[{self.current_index + 1}/{len(self.current_commands)}] Converting: {file.name}")

        # Run in thread
        self.worker = ProcessWorker(cmd)
        self.worker.output.connect(self.log_output.append)
        self.worker.finished.connect(self.on_single_conversion_finished)

        self.thread = threading.Thread(target=self.worker.run)
        self.thread.start()

    def on_single_conversion_finished(self, exit_code):
        """Handle single file conversion completion."""
        if exit_code == 0:
            self.log_output.append("✓ Complete\n")
        else:
            self.log_output.append(f"✗ Failed with exit code {exit_code}\n")

        # Move to next file
        self.current_index += 1
        self.run_next_conversion()

    def cancel_conversion(self):
        """Cancel the current conversion."""
        if self.worker and self.worker.process:
            self.worker.process.terminate()
            self.log_output.append("\nConversion cancelled by user")
            self.conversion_finished(1)

    def conversion_finished(self, exit_code):
        """Handle batch conversion completion."""
        self.convert_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)

        if exit_code == 0:
            self.log_output.append("\n✓ All conversions completed successfully")
            self.log_output.append(f"Output saved to: {self.output_input.text()}")


class AudioToolsApp(QMainWindow):
    """Main application window."""

    def __init__(self):
        super().__init__()
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("AudioTools - YouTube Downloader & Audio Separator")
        self.setGeometry(100, 100, 900, 700)

        # Set window icon
        if ICON_PATH.exists():
            self.setWindowIcon(QIcon(str(ICON_PATH)))

        # Central widget with tabs
        central = QWidget()
        self.setCentralWidget(central)

        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)

        # Tab widget - store references for cross-tab communication
        self.tabs = QTabWidget()

        self.downloader_tab = YouTubeDownloaderTab()
        self.demucs_tab = DemucsTab()
        self.search_tab = YouTubeSearchTab(downloader_tab=self.downloader_tab, demucs_tab=self.demucs_tab)
        self.converter_tab = AudioConverterTab()

        self.tabs.addTab(self.search_tab, "YouTube Search")
        self.tabs.addTab(self.downloader_tab, "YouTube Downloader")
        self.tabs.addTab(self.demucs_tab, "Audio Separation (Demucs)")
        self.tabs.addTab(self.converter_tab, "Audio Converter")

        # Connect search tab to downloader tab
        self.search_tab.urls_selected.connect(self.send_urls_to_downloader)

        layout.addWidget(self.tabs)

        # Bottom control buttons
        control_layout = QHBoxLayout()
        control_layout.addStretch()

        restart_btn = QPushButton("🔄 Restart")
        restart_btn.clicked.connect(self.restart_app)
        restart_btn.setMaximumWidth(120)
        restart_btn.setMinimumHeight(28)
        control_layout.addWidget(restart_btn)

        close_btn = QPushButton("✕ Close")
        close_btn.clicked.connect(self.close)
        close_btn.setMaximumWidth(120)
        close_btn.setMinimumHeight(28)
        control_layout.addWidget(close_btn)

        layout.addLayout(control_layout)

    def restart_app(self):
        """Restart the application."""
        # Set flag to indicate we want to restart
        QApplication.instance().setProperty("restart", True)
        # Close the application
        QApplication.quit()

    def send_urls_to_downloader(self, urls):
        """Send URLs from search tab to downloader tab."""
        # Get existing URLs in downloader
        existing_text = self.downloader_tab.url_input.toPlainText().strip()

        # Combine existing and new URLs
        if existing_text:
            all_urls = existing_text + '\n' + '\n'.join(urls)
        else:
            all_urls = '\n'.join(urls)

        # Set URLs in downloader tab
        self.downloader_tab.url_input.setPlainText(all_urls)

        # Switch to downloader tab
        self.tabs.setCurrentWidget(self.downloader_tab)


def set_dark_theme(app):
    """Apply dark theme to the application."""
    app.setStyle("Fusion")

    dark_palette = QPalette()
    dark_palette.setColor(QPalette.ColorRole.Window, QColor(53, 53, 53))
    dark_palette.setColor(QPalette.ColorRole.WindowText, Qt.GlobalColor.white)
    dark_palette.setColor(QPalette.ColorRole.Base, QColor(25, 25, 25))
    dark_palette.setColor(QPalette.ColorRole.AlternateBase, QColor(53, 53, 53))
    dark_palette.setColor(QPalette.ColorRole.ToolTipBase, Qt.GlobalColor.white)
    dark_palette.setColor(QPalette.ColorRole.ToolTipText, Qt.GlobalColor.white)
    dark_palette.setColor(QPalette.ColorRole.Text, Qt.GlobalColor.white)
    dark_palette.setColor(QPalette.ColorRole.Button, QColor(53, 53, 53))
    dark_palette.setColor(QPalette.ColorRole.ButtonText, Qt.GlobalColor.white)
    dark_palette.setColor(QPalette.ColorRole.BrightText, Qt.GlobalColor.red)
    dark_palette.setColor(QPalette.ColorRole.Link, QColor(42, 130, 218))
    dark_palette.setColor(QPalette.ColorRole.Highlight, QColor(42, 130, 218))
    dark_palette.setColor(QPalette.ColorRole.HighlightedText, Qt.GlobalColor.black)

    app.setPalette(dark_palette)

    # Additional styling
    app.setStyleSheet("""
        QGroupBox {
            border: 1px solid #555;
            border-radius: 5px;
            margin-top: 10px;
            padding-top: 10px;
            font-weight: bold;
        }
        QGroupBox::title {
            subcontrol-origin: margin;
            left: 10px;
            padding: 0 5px;
        }
        QPushButton {
            border: 1px solid #555;
            border-radius: 3px;
            padding: 5px 15px;
            background-color: #444;
        }
        QPushButton:hover {
            background-color: #555;
        }
        QPushButton:pressed {
            background-color: #333;
        }
        QPushButton:disabled {
            background-color: #2a2a2a;
            color: #666;
        }
        QTextEdit, QLineEdit {
            border: 1px solid #555;
            border-radius: 3px;
            padding: 3px;
            background-color: #1a1a1a;
        }
        QComboBox {
            border: 1px solid #555;
            border-radius: 3px;
            padding: 3px;
            background-color: #444;
        }
        QComboBox:hover {
            background-color: #555;
        }
        QComboBox::drop-down {
            border: none;
        }
        QComboBox QAbstractItemView {
            background-color: #444;
            selection-background-color: #555;
        }
    """)


def exception_hook(exc_type, exc_value, exc_traceback):
    """Global exception handler to catch and log all unhandled exceptions."""
    log_crash(
        f"Unhandled exception: {exc_type.__name__}: {exc_value}",
        (exc_type, exc_value, exc_traceback)
    )
    # Call the default handler
    sys.__excepthook__(exc_type, exc_value, exc_traceback)


def main():
    # Install global exception handler
    sys.excepthook = exception_hook

    # Set Windows app user model ID for taskbar icon
    if sys.platform == 'win32':
        myappid = 'AudioTools.YTDownloader.Demucs.1.0'
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)

    try:
        app = QApplication(sys.argv)
        set_dark_theme(app)

        # Set application icon (for taskbar)
        if ICON_PATH.exists():
            app.setWindowIcon(QIcon(str(ICON_PATH)))

        window = AudioToolsApp()
        window.show()

        exit_code = app.exec()

        # Check if restart was requested
        if app.property("restart"):
            os.execl(sys.executable, sys.executable, *sys.argv)

        sys.exit(exit_code)

    except Exception as e:
        log_crash(f"Exception in main(): {e}", sys.exc_info())
        raise


if __name__ == '__main__':
    main()
