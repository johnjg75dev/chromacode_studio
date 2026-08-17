using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Threading.Tasks;
using System.Windows.Forms;
using InTheHand.Net.Bluetooth;
using InTheHand.Net.Sockets;

namespace BarcodeCaptureApp
{
    internal static class Program
    {
        [STAThread]
        static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new MainForm());
        }
    }

    public class MainForm : Form
    {
        // Bluetooth SPP UUID (must match Android app)
        private static readonly Guid SppUuid = new Guid("12345678-1234-1234-1234-123456789abc");

        private BluetoothListener? _listener;
        private BluetoothClient? _client;
        private NetworkStream? _stream;
        private bool _isListening;
        private bool _isConnected;

        private ImageList _imageList;
        private int _currentImageIndex;
        private int _currentId;
        private string _saveDirectory = Environment.CurrentDirectory;
        private string _groundTruthFolder = Environment.CurrentDirectory;

        // Modern UI Controls
        private Panel _headerPanel;
        private Panel _contentPanel;
        private Panel _logPanel;
        private FlowLayoutPanel _buttonPanel;
        private Label _titleLabel;
        private Label _statusLabel;
        private Label _connectionLabel;
        private RichTextBox _logBox;
        private PictureBox _pictureBox;
        private Button _btnLoadImages;
        private Button _btnStartSession;
        private Button _btnSelectSaveDir;
        private Button _btnBluetooth;
        private Label _lblIdTitle;
        private Label _lblIdValue;

        // Modern Color Palette
        private readonly Color _bgDark = Color.FromArgb(20, 20, 25);
        private readonly Color _bgPanel = Color.FromArgb(30, 30, 35);
        private readonly Color _bgInput = Color.FromArgb(45, 45, 50);
        private readonly Color _accent = Color.FromArgb(0, 190, 255); // Cyan
        private readonly Color _accentHover = Color.FromArgb(0, 210, 255);
        private readonly Color _textMain = Color.FromArgb(230, 230, 230);
        private readonly Color _textMuted = Color.FromArgb(160, 160, 165);
        private readonly Color _border = Color.FromArgb(60, 60, 65);
        private readonly Color _success = Color.FromArgb(0, 200, 100);
        private readonly Color _error = Color.FromArgb(255, 80, 80);
        private readonly Color _warning = Color.FromArgb(255, 180, 0);

        private byte[]? _pendingImageBuffer;
        private int _pendingImageSize;
        private int _receivedChunkCount;
        private int _expectedTotalChunks;
        private StringBuilder _chunkBuffer;

        public MainForm()
        {
            Text = "Barcode Capture Server";
            StartPosition = FormStartPosition.CenterScreen;
            MinimumSize = new Size(1100, 750);
            Size = new Size(1400, 900);
            
            _imageList = new ImageList();
            _currentImageIndex = 0;
            _currentId = 1;
            _chunkBuffer = new StringBuilder();

            InitializeComponent();
            ApplyModernTheme();
        }

        private void InitializeComponent()
        {
            // Main Layout - TableLayoutPanel for structured layout
            var mainLayout = new TableLayoutPanel
            {
                Dock = DockStyle.Fill,
                ColumnCount = 1,
                RowCount = 3,
                Padding = new Padding(0),
                BackColor = _bgDark
            };
            mainLayout.RowStyles.Add(new RowStyle(SizeType.Absolute, 70)); // Header
            mainLayout.RowStyles.Add(new RowStyle(SizeType.Percent, 100F)); // Content
            mainLayout.RowStyles.Add(new RowStyle(SizeType.Absolute, 180)); // Log

            // Header Panel
            _headerPanel = new Panel
            {
                Dock = DockStyle.Top,
                Height = 70,
                BackColor = _bgPanel,
                Padding = new Padding(30, 15, 30, 15)
            };

            _titleLabel = new Label
            {
                Text = "BARCODE CAPTURE SERVER",
                Font = new Font("Segoe UI Semibold", 16F, FontStyle.Regular),
                ForeColor = _textMain,
                AutoSize = true,
                Location = new Point(0, 8)
            };

            _statusLabel = new Label
            {
                Text = "READY",
                Font = new Font("Segoe UI", 9F, FontStyle.Bold),
                ForeColor = _textMuted,
                AutoSize = true,
                Location = new Point(0, 38)
            };

            _connectionLabel = new Label
            {
                Text = "● DISCONNECTED",
                Font = new Font("Segoe UI", 9F, FontStyle.Bold),
                ForeColor = _error,
                AutoSize = true,
                Anchor = AnchorStyles.Right | AnchorStyles.Top,
                Location = new Point(0, 38)
            };

            _headerPanel.Controls.Add(_titleLabel);
            _headerPanel.Controls.Add(_statusLabel);
            _headerPanel.Controls.Add(_connectionLabel);

            // Content Panel
            _contentPanel = new Panel
            {
                Dock = DockStyle.Fill,
                BackColor = _bgDark,
                Padding = new Padding(30)
            };

            var contentLayout = new TableLayoutPanel
            {
                Dock = DockStyle.Fill,
                ColumnCount = 2,
                RowCount = 1,
                BackColor = Color.Transparent,
                Padding = new Padding(0)
            };
            contentLayout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 65F));
            contentLayout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 35F));

            // Left: Image Preview Card
            var previewCard = CreateModernCard("Ground Truth Preview");
            _pictureBox = new PictureBox
            {
                Dock = DockStyle.Fill,
                SizeMode = PictureBoxSizeMode.Zoom,
                BackColor = Color.Black,
                Margin = new Padding(20, 15, 20, 20),
                BorderStyle = BorderStyle.None
            };
            previewCard.Controls.Add(_pictureBox);
            contentLayout.Controls.Add(previewCard, 0, 0);

            // Right: Controls Card
            var controlsCard = CreateModernCard("Session Controls");
            _buttonPanel = new FlowLayoutPanel
            {
                Dock = DockStyle.Fill,
                FlowDirection = FlowDirection.TopDown,
                WrapContents = false,
                Padding = new Padding(20, 15, 20, 20),
                BackColor = Color.Transparent,
                AutoScroll = true
            };

            // ID Display
            var idContainer = new Panel
            {
                Width = controlsCard.Width - 50,
                Height = 80,
                BackColor = Color.Transparent,
                Margin = new Padding(0, 0, 0, 15)
            };
            _lblIdTitle = new Label
            {
                Text = "CURRENT ID",
                ForeColor = _textMuted,
                AutoSize = true,
                Font = new Font("Segoe UI", 9F, FontStyle.Regular),
                Location = new Point(0, 5)
            };
            _lblIdValue = new Label
            {
                Text = "1",
                ForeColor = _accent,
                AutoSize = true,
                Font = new Font("Segoe UI Semibold", 32F, FontStyle.Regular),
                Location = new Point(0, 28)
            };
            idContainer.Controls.Add(_lblIdTitle);
            idContainer.Controls.Add(_lblIdValue);
            _buttonPanel.Controls.Add(idContainer);

            // Action Buttons
            _btnLoadImages = CreateModernButton("📁 Load Ground Truth Images", 220);
            _btnLoadImages.Click += BtnLoadImages_Click;

            _btnStartSession = CreateModernButton("▶ Start Capture Session", 220);
            _btnStartSession.Enabled = false;
            _btnStartSession.Click += BtnStartSession_Click;

            _btnSelectSaveDir = CreateModernButton("💾 Select Save Directory", 220);
            _btnSelectSaveDir.Click += BtnSelectSaveDir_Click;

            _btnBluetooth = CreateModernButton("📶 Start Bluetooth Server", 220);
            _btnBluetooth.BackColor = _accent;
            _btnBluetooth.ForeColor = Color.Black;
            _btnBluetooth.Click += BtnStartBluetooth_Click;

            _buttonPanel.Controls.Add(_btnLoadImages);
            _buttonPanel.Controls.Add(_btnStartSession);
            _buttonPanel.Controls.Add(_btnSelectSaveDir);
            _buttonPanel.Controls.Add(_btnBluetooth);

            controlsCard.Controls.Add(_buttonPanel);
            contentLayout.Controls.Add(controlsCard, 1, 0);
            _contentPanel.Controls.Add(contentLayout);

            // Log Panel
            _logPanel = new Panel
            {
                Dock = DockStyle.Bottom,
                Height = 180,
                BackColor = _bgPanel,
                Padding = new Padding(30, 15, 30, 20)
            };

            var lblLogTitle = new Label
            {
                Text = "EVENT LOG",
                ForeColor = _textMuted,
                AutoSize = true,
                Font = new Font("Segoe UI", 9F, FontStyle.Regular),
                Location = new Point(0, 0)
            };

            _logBox = new RichTextBox
            {
                Dock = DockStyle.Bottom,
                Height = 135,
                BackColor = _bgDark,
                ForeColor = _textMuted,
                BorderStyle = BorderStyle.None,
                Font = new Font("Consolas", 9F, FontStyle.Regular),
                ReadOnly = true,
                ScrollBars = RichTextBoxScrollBars.Vertical,
                WordWrap = false
            };

            _logPanel.Controls.Add(lblLogTitle);
            _logPanel.Controls.Add(_logBox);

            // Assemble Main Layout
            Controls.Add(_contentPanel);
            Controls.Add(_logPanel);
            
            _headerPanel.Controls.Add(_titleLabel);
            _headerPanel.Controls.Add(_statusLabel);
            _headerPanel.Controls.Add(_connectionLabel);
            Controls.Add(_headerPanel);
        }

        private void ApplyModernTheme()
        {
            BackColor = _bgDark;
            Font = new Font("Segoe UI", 10F, FontStyle.Regular);
            
            // Add bottom border to header
            _headerPanel.Paint += (s, e) =>
            {
                using var pen = new Pen(_accent, 2);
                e.Graphics.DrawLine(pen, 0, _headerPanel.Height - 1, _headerPanel.Width, _headerPanel.Height - 1);
            };

            // Position connection label on right
            _headerPanel.Resize += (s, e) =>
            {
                _connectionLabel.Location = new Point(_headerPanel.Width - _connectionLabel.Width - 30, 38);
            };
        }

        private Panel CreateModernCard(string title)
        {
            var panel = new Panel
            {
                Dock = DockStyle.Fill,
                BackColor = _bgPanel,
                Padding = new Padding(0),
                Margin = new Padding(0, 0, 20, 0),
                MinimumSize = new Size(300, 400)
            };

            panel.Paint += (s, e) =>
            {
                // Background
                using var bgBrush = new SolidBrush(_bgPanel);
                e.Graphics.FillRectangle(bgBrush, panel.ClientRectangle);

                // Border
                using var borderPen = new Pen(_border, 1);
                e.Graphics.DrawRectangle(borderPen, 0, 0, panel.Width - 1, panel.Height - 1);

                // Title background strip
                using var titleBrush = new SolidBrush(Color.FromArgb(35, 35, 40));
                e.Graphics.FillRectangle(titleBrush, 0, 0, panel.Width, 45);

                // Title text
                using var titleFont = new Font("Segoe UI Semibold", 11F, FontStyle.Regular);
                using var textBrush = new SolidBrush(_textMain);
                e.Graphics.DrawString(title, titleFont, textBrush, 20, 14);

                // Accent line under title
                using var accentPen = new Pen(_accent, 2);
                e.Graphics.DrawLine(accentPen, 20, 43, 100, 43);
            };

            return panel;
        }

        private Button CreateModernButton(string text, int width)
        {
            var btn = new Button
            {
                Text = text,
                Width = width,
                Height = 48,
                FlatStyle = FlatStyle.Flat,
                BackColor = _bgInput,
                ForeColor = _textMain,
                Font = new Font("Segoe UI Semibold", 10F, FontStyle.Regular),
                Cursor = Cursors.Hand,
                Margin = new Padding(0, 0, 0, 12),
                TextAlign = ContentAlignment.MiddleLeft
            };
            btn.FlatAppearance.BorderSize = 0;
            btn.FlatAppearance.MouseOverBackColor = _border;
            btn.FlatAppearance.MouseDownBackColor = _accent;
            
            btn.MouseEnter += (s, e) => { if (btn.BackColor != _accent && btn.Enabled) btn.BackColor = _border; };
            btn.MouseLeave += (s, e) => { if (btn.BackColor != _accent && btn.Enabled) btn.BackColor = _bgInput; };
            btn.EnabledChanged += (s, e) =>
            {
                if (!btn.Enabled)
                {
                    btn.BackColor = Color.FromArgb(40, 40, 45);
                    btn.ForeColor = Color.FromArgb(100, 100, 105);
                }
                else if (btn.BackColor != _accent)
                {
                    btn.BackColor = _bgInput;
                    btn.ForeColor = _textMain;
                }
            };

            return btn;
        }

        private void Log(string message)
        {
            if (InvokeRequired)
            {
                Invoke(new Action<string>(Log), message);
                return;
            }
            _logBox.AppendText($"[{DateTime.Now:HH:mm:ss}] {message}{Environment.NewLine}");
            _logBox.ScrollToCaret();
        }

        private void UpdateConnectionStatus(bool isConnected, string statusText)
        {
            if (InvokeRequired)
            {
                Invoke(new Action<bool, string>(UpdateConnectionStatus), isConnected, statusText);
                return;
            }
            
            _connectionLabel.Text = $"● {(isConnected ? "CONNECTED" : "DISCONNECTED")}";
            _connectionLabel.ForeColor = isConnected ? _success : _error;
            _statusLabel.Text = statusText;
        }

        private void UpdateIdDisplay(int id)
        {
            if (InvokeRequired)
            {
                Invoke(new Action<int>(UpdateIdDisplay), id);
                return;
            }
            _lblIdValue.Text = id.ToString();
        }

        private void BtnLoadImages_Click(object? sender, EventArgs e)
        {
            using var dialog = new FolderBrowserDialog
            {
                Description = "Select folder containing ground truth images"
            };
            if (dialog.ShowDialog() == DialogResult.OK)
            {
                _groundTruthFolder = dialog.SelectedPath;
                LoadGroundTruthImages();
            }
        }

        private void LoadGroundTruthImages()
        {
            _imageList.Images.Clear();
            var supportedExtensions = new[] { ".png", ".jpg", ".jpeg", ".bmp" };

            var files = Directory.GetFiles(_groundTruthFolder)
                .Where(f => supportedExtensions.Contains(Path.GetExtension(f).ToLower()))
                .OrderBy(f => f)
                .ToArray();

            foreach (var file in files)
            {
                try
                {
                    var img = Image.FromFile(file);
                    _imageList.Images.Add(img);
                }
                catch (Exception ex)
                {
                    Log($"Failed to load {file}: {ex.Message}");
                }
            }

            _btnStartSession.Enabled = _imageList.Images.Count > 0;
            _statusLabel.Text = $"Status: {_imageList.Images.Count} images loaded";
            Log($"Loaded {_imageList.Images.Count} ground truth images from {_groundTruthFolder}");
        }

        private void BtnSelectSaveDir_Click(object? sender, EventArgs e)
        {
            using var dialog = new FolderBrowserDialog
            {
                Description = "Select directory to save captured images"
            };
            if (dialog.ShowDialog() == DialogResult.OK)
            {
                _saveDirectory = dialog.SelectedPath;
                Log($"Save directory set to: {_saveDirectory}");
            }
        }

        private async void BtnStartBluetooth_Click(object? sender, EventArgs e)
        {
            if (_isListening)
            {
                StopBluetoothServer();
                return;
            }

            try
            {
                _listener = new BluetoothListener(SppUuid);
                _listener.Start();
                _isListening = true;
                UpdateConnectionStatus(false, "WAITING FOR PHONE...");
                Log("Bluetooth SPP server started. Waiting for phone connection...");

                await Task.Run(AcceptClientAsync);
            }
            catch (Exception ex)
            {
                Log($"Bluetooth server error: {ex.Message}");
                UpdateConnectionStatus(false, "ERROR");
            }
        }

        private async Task AcceptClientAsync()
        {
            while (_isListening)
            {
                try
                {
                    _client = await _listener!.AcceptBluetoothClientAsync();
                    _stream = _client.GetStream();
                    _isConnected = true;

                    Invoke(new Action(() =>
                    {
                        UpdateConnectionStatus(true, "CONNECTED");
                        Log($"Phone connected: {_client.RemoteEndPoint}");
                    }));

                    await ProcessMessagesAsync();
                }
                catch (Exception ex) when (_isListening)
                {
                    Log($"Connection error: {ex.Message}");
                    await Task.Delay(1000);
                }
            }
        }

        private void StopBluetoothServer()
        {
            _isListening = false;
            _isConnected = false;
            _stream?.Close();
            _client?.Close();
            _listener?.Stop();
            _listener = null;
            _client = null;
            _stream = null;

            UpdateConnectionStatus(false, "STOPPED");
            Log("Bluetooth server stopped");
        }

        private async Task ProcessMessagesAsync()
        {
            var buffer = new byte[4096];
            var frameBuffer = new List<byte>();
            int expectedFrameLength = -1;

            while (_isConnected && _stream != null)
            {
                try
                {
                    int bytesRead = await _stream.ReadAsync(buffer.AsMemory(0, buffer.Length));
                    if (bytesRead == 0) break; // Connection closed

                    frameBuffer.AddRange(buffer.Take(bytesRead));

                    while (frameBuffer.Count >= 7) // Minimum frame size: magic(2) + type(1) + length(4)
                    {
                        // Check magic bytes
                        if (frameBuffer[0] != 0xBE || frameBuffer[1] != 0xEF)
                        {
                            Log("Invalid magic bytes, discarding...");
                            frameBuffer.RemoveAt(0);
                            continue;
                        }

                        var messageType = frameBuffer[2];
                        int payloadLength = (frameBuffer[3] << 24) | (frameBuffer[4] << 16) |
                                           (frameBuffer[5] << 8) | frameBuffer[6];

                        if (frameBuffer.Count < 7 + payloadLength)
                            break; // Wait for more data

                        var payload = frameBuffer.Skip(7).Take(payloadLength).ToArray();
                        frameBuffer.RemoveRange(0, 7 + payloadLength);

                        await HandleMessageAsync(messageType, payload);
                    }
                }
                catch (Exception ex)
                {
                    Log($"Receive error: {ex.Message}");
                    break;
                }
            }

            _isConnected = false;
            Invoke(new Action(() =>
            {
                UpdateConnectionStatus(false, "DISCONNECTED");
            }));
            Log("Phone disconnected");
        }

        private async Task HandleMessageAsync(byte messageType, byte[] payload)
        {
            switch (messageType)
            {
                case 0x01: // HELLO
                    await HandleHelloAsync(payload);
                    break;
                case 0x04: // CAPTURE_READY
                    await HandleCaptureReadyAsync(payload);
                    break;
                case 0x05: // CAPTURE_DONE
                    await HandleCaptureDoneAsync(payload);
                    break;
                case 0x06: // IMAGE_DATA
                    await HandleImageDataAsync(payload);
                    break;
                case 0x0B: // REQUEST_NEXT
                    await HandleRequestNextAsync(payload);
                    break;
                case 0x08: // ERROR
                    await HandleErrorAsync(payload);
                    break;
                default:
                    Log($"Unknown message type: 0x{messageType:X2}");
                    break;
            }
        }

        private async Task HandleHelloAsync(byte[] payload)
        {
            var json = Encoding.UTF8.GetString(payload);
            Log($"Phone HELLO: {json}");

            var response = new
            {
                version = "1.0.0",
                current_id = _currentId,
                capabilities = new[] { "crop", "homography", "metadata" }
            };

            await SendFrameAsync(0x02, JsonSerializer.SerializeToUtf8Bytes(response));
        }

        private async Task HandleCaptureReadyAsync(byte[] payload)
        {
            var json = Encoding.UTF8.GetString(payload);
            Log($"Phone CAPTURE_READY: {json}");
        }

        private async Task HandleCaptureDoneAsync(byte[] payload)
        {
            var json = Encoding.UTF8.GetString(payload);
            Log($"Phone CAPTURE_DONE: {json}");

            try
            {
                using var doc = JsonDocument.Parse(json);
                var root = doc.RootElement;

                var id = root.GetProperty("id").GetInt32();
                var imageSize = root.GetProperty("image").GetProperty("size_bytes").GetInt32();
                var expectedChecksum = root.GetProperty("image").GetProperty("checksum_sha256").GetString();

                // Validate ID matches current expected ID
                if (id != _currentId)
                {
                    Log($"WARNING: Received ID {id} but expecting {_currentId}");
                }

                _pendingImageSize = imageSize;
                _pendingImageBuffer = new byte[imageSize];
                _receivedChunkCount = 0;
                _expectedTotalChunks = (imageSize + 4095) / 4096;

                Log($"Expecting image {id}.jpg ({imageSize} bytes, {_expectedTotalChunks} chunks, checksum: {expectedChecksum?.Substring(0, 16)}...)");
            }
            catch (Exception ex)
            {
                Log($"Error parsing CAPTURE_DONE: {ex.Message}");
                var errorResponse = new { status = "error", message = ex.Message };
                await SendFrameAsync(0x08, JsonSerializer.SerializeToUtf8Bytes(errorResponse));
            }
        }

        private async Task HandleImageDataAsync(byte[] payload)
        {
            if (_pendingImageBuffer == null)
            {
                Log("IMAGE_DATA received but no pending image buffer");
                return;
            }

            // Parse chunk info from JSON prefix or use raw binary
            // For simplicity, assume payload is raw image chunk
            int offset = _receivedChunkCount * 4096;
            int copyLength = Math.Min(payload.Length, _pendingImageBuffer.Length - offset);

            Buffer.BlockCopy(payload, 0, _pendingImageBuffer, offset, copyLength);
            _receivedChunkCount++;

            Log($"Received chunk {_receivedChunkCount}/{_expectedTotalChunks}");

            if (_receivedChunkCount >= _expectedTotalChunks)
            {
                // Image complete
                await SaveCapturedImageAsync();
            }
        }

        private async Task SaveCapturedImageAsync()
        {
            try
            {
                // Compute checksum of received data
                using var sha256 = SHA256.Create();
                var computedChecksum = BitConverter.ToString(sha256.ComputeHash(_pendingImageBuffer!))
                    .Replace("-", "").ToLower();

                // Save image
                var imagePath = Path.Combine(_saveDirectory, $"{_currentId}.jpg");
                await File.WriteAllBytesAsync(imagePath, _pendingImageBuffer!);

                Log($"Saved image to {imagePath} (checksum: {computedChecksum.Substring(0, 16)}...)");

                // Send ACK with status
                var ackResponse = new
                {
                    status = "ok",
                    acknowledged_id = _currentId
                };
                await SendFrameAsync(0x07, JsonSerializer.SerializeToUtf8Bytes(ackResponse));

                // Increment ID for next capture
                _currentId++;
                UpdateIdDisplay(_currentId);

                // Advance to next ground truth image
                AdvanceToNextImage();
            }
            catch (Exception ex)
            {
                Log($"Error saving image: {ex.Message}");
                var errorResponse = new
                {
                    status = "error",
                    message = ex.Message
                };
                await SendFrameAsync(0x08, JsonSerializer.SerializeToUtf8Bytes(errorResponse));
            }
            finally
            {
                _pendingImageBuffer = null;
            }
        }

        private async Task HandleRequestNextAsync(byte[] payload)
        {
            Log("Phone requested next image");
            AdvanceToNextImage();
        }

        private async Task HandleErrorAsync(byte[] payload)
        {
            var json = Encoding.UTF8.GetString(payload);
            Log($"Phone ERROR: {json}");
        }

        private void AdvanceToNextImage()
        {
            if (_currentImageIndex < _imageList.Images.Count - 1)
            {
                _currentImageIndex++;
                DisplayCurrentImage();
            }
            else
            {
                Log("All images displayed. Session complete.");
                _statusLabel.Text = "Status: Session Complete";
            }
        }

        private void DisplayCurrentImage()
        {
            if (_currentImageIndex >= 0 && _currentImageIndex < _imageList.Images.Count)
            {
                _pictureBox.Image?.Dispose();
                _pictureBox.Image = new Bitmap(_imageList.Images[_currentImageIndex]);

                // Send DISPLAY_IMAGE to phone
                var displayInfo = new
                {
                    id = _currentId,
                    timestamp = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds(),
                    screen_width = Screen.PrimaryScreen!.Bounds.Width,
                    screen_height = Screen.PrimaryScreen.Bounds.Height,
                    image_width = _pictureBox.Image.Width,
                    image_height = _pictureBox.Image.Height
                };

                _ = SendFrameAsync(0x03, JsonSerializer.SerializeToUtf8Bytes(displayInfo));
                Log($"Displaying image ID {_currentId}");
            }
        }

        private void BtnStartSession_Click(object? sender, EventArgs e)
        {
            if (!_isConnected)
            {
                Log("Cannot start session: Phone not connected");
                return;
            }

            _currentImageIndex = 0;
            _currentId = 1;
            UpdateIdDisplay(_currentId);

            DisplayCurrentImage();
            Log("Capture session started");
        }

        private async Task SendFrameAsync(byte messageType, byte[] payload)
        {
            if (_stream == null || !_isConnected)
            {
                Log("Cannot send: Not connected");
                return;
            }

            var frame = new List<byte>();
            frame.Add(0xBE); // Magic
            frame.Add(0xEF);
            frame.Add(messageType);
            
            // Convert length to big-endian (network order)
            int networkOrderLength = IPAddress.HostToNetworkOrder(payload.Length);
            byte[] lengthBytes = BitConverter.GetBytes(networkOrderLength);
            frame.AddRange(lengthBytes);
            frame.AddRange(payload);

            await _stream.WriteAsync(frame.ToArray().AsMemory());
            await _stream.FlushAsync();
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            _isListening = false;
            _isConnected = false;
            _stream?.Close();
            _client?.Close();
            _listener?.Stop();
            base.OnFormClosing(e);
        }
    }
}
