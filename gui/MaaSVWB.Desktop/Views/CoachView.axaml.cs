using System.Diagnostics;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.Platform.Storage;
using Avalonia.Threading;
using MaaSVWB.Desktop.Services;

namespace MaaSVWB.Desktop.Views;

internal static class CoachProcess
{
    internal static readonly string Root = ProjectLocator.FindProjectRoot(false);
    internal static readonly string Home = Path.Combine(Root, "config", "coach");
    internal static async Task<string> Run(params string[] args)
    {
        var info = new ProcessStartInfo(Path.Combine(Root, ".venv", "Scripts", "python.exe"))
        {
            UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = Root,
            RedirectStandardOutput = true, RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8
        };
        foreach (var arg in new[] { "-X", "utf8", "tools/run_coach.py" }.Concat(args))
            info.ArgumentList.Add(arg);
        using var p = Process.Start(info) ?? throw new IOException("无法启动本地教练");
        if (args[0] == "train")
            try { p.PriorityClass = ProcessPriorityClass.BelowNormal; } catch (InvalidOperationException) { }
        var output = p.StandardOutput.ReadToEndAsync();
        var error = p.StandardError.ReadToEndAsync();
        await p.WaitForExitAsync();
        if (p.ExitCode != 0)
            throw new IOException((await error).Trim().Split('\n').LastOrDefault() ?? $"进程退出 {p.ExitCode}");
        return (await output).Trim();
    }
    internal static JsonNode? Load(string name)
    {
        var path = Path.Combine(Home, name);
        return File.Exists(path) ? JsonNode.Parse(File.ReadAllText(path)) : null;
    }
}

public partial class CoachView : UserControl
{
    private JsonNode? _fields;
    private Window? _overlay;
    private readonly TextBlock _message = new() { Margin = new(16), TextWrapping = Avalonia.Media.TextWrapping.Wrap };
    private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromSeconds(1) };
    private DateTime _since;
    private string? _token;
    internal void ConnectDesktop()
    {
        if (Desktop.IsChecked==true) return;
        Desktop.IsChecked=true;
        ToggleDesktop(this, new RoutedEventArgs());
    }
    private async void ToggleDesktop(object? sender, RoutedEventArgs e)
    {
        if (Desktop.IsChecked!=true) { Freeze(); return; }
        Listen.IsChecked=false;
        var id=Guid.NewGuid().ToString("N");
        _token=id;
        _since=DateTime.UtcNow;
        _timer.Start();
        Refresh();
        try { await CoachProcess.Run("watch",id); }
        catch (Exception ex)
        {
            if (_token==id) { Freeze(); Info.Text=ex.Message; }
        }
    }
    private void EndWindow()
    {
        Desktop.IsChecked=false;
        _token=null;
        try { File.Delete(Path.Combine(CoachProcess.Home,"window.listen")); }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }
    public CoachView()
    {
        InitializeComponent();
        _timer.Tick += (_, _) => Refresh();
    }
    private void ToggleLive(object? sender, RoutedEventArgs e)
    {
        EndWindow();
        if (Listen.IsChecked == true)
        {
            _since = DateTime.UtcNow;
            _timer.Start();
            Refresh();
        }
        else Freeze();
    }
    private void Freeze()
    {
        EndWindow();
        _timer.Stop();
        Listen.IsChecked = false;
        Info.Text = "已冻结当前读数。重新开启跟随可更新局面。";
    }
    private void Refresh()
    {
        try
        {
            Directory.CreateDirectory(CoachProcess.Home);
            string file = _token==null ? "live.json" : "window.json";
            var marker=Path.Combine(CoachProcess.Home,_token==null?"listen":"window.listen");
            if (File.Exists(marker) && File.ReadAllText(marker)==(_token??"1"))
                File.SetLastWriteTimeUtc(marker,DateTime.UtcNow);
            else File.WriteAllText(marker,_token??"1");
            var time = File.GetLastWriteTimeUtc(Path.Combine(CoachProcess.Home,file));
            if (time < _since || (DateTime.UtcNow-time).TotalSeconds > 5)
            {
                Snapshot.Text = _token!=null ? "正在连接游戏窗口…" : "等待记牌器的独立监听帧，请在记牌器中连接设备并启动监听。";
                _fields = null;
                Advice.Text = _message.Text = "没有新画面，已清空建议。";
                return;
            }
            Display(CoachProcess.Load(file)!);
        }
        catch (Exception ex) { Info.Text = ex.Message; }
    }
    private void Display(JsonNode obj)
    {
        _fields = obj["fields"];
        Snapshot.Text = obj["summary"]?.ToString();
        Advice.Text = _message.Text = obj["advice"]?.ToString();
        Info.Text = $"读取于 {DateTime.Now:HH:mm:ss}    ·    ? 代表未知";
    }
    private async void Photo(object? sender, RoutedEventArgs e)
    {
        try
        {
            var files = await TopLevel.GetTopLevel(this)!.StorageProvider.OpenFilePickerAsync(new()
                { Title = "选择对局截图", FileTypeFilter = [FilePickerFileTypes.ImageAll] });
            if (files.FirstOrDefault()?.TryGetLocalPath() is not string path) return;
            Freeze();
            Info.Text = "本地 OCR 识别中…";
            _fields = null;
            Advice.Text = _message.Text = "";
            var obj = JsonNode.Parse(await CoachProcess.Run("photo",path));
            if (!_timer.IsEnabled) Display(obj!);
        }
        catch (Exception ex) { Info.Text = ex.Message; }
    }
    private void CopyState(object? sender, RoutedEventArgs e)
    {
        if (_fields == null) { Info.Text = "当前没有可以核对的读数。"; return; }
        Freeze();
        Me.Text = _fields["me"]?.ToString();
        Them.Text = _fields["them"]?.ToString();
        PP.Text = _fields["pp"]?.ToString();
        Grave.Text = _fields["grave"]?.ToString();
        Cards.Text = _fields["cards"]?.ToString();
        Slots.Text = Attack.Text = "";
        OpenLane.IsChecked = false;
    }
    private async void Plan(object? sender, RoutedEventArgs e)
    {
        Freeze();
        var input = new { me=Me.Text, them=Them.Text, pp=PP.Text, grave=Grave.Text,
            slots=Slots.Text, attack=Attack.Text, cards=Cards.Text ?? "", open=OpenLane.IsChecked==true };
        Advice.Text = _message.Text = "";
        try
        {
            var answer = await CoachProcess.Run("plan", JsonSerializer.Serialize(input));
            if (!_timer.IsEnabled) Advice.Text = _message.Text = answer;
        }
        catch (Exception ex) { Info.Text = ex.Message; }
    }
    private void Overlay(object? sender, RoutedEventArgs e)
    {
        if (_overlay != null) { _overlay.Close(); return; }
        _message.Text = Advice.Text;
        _overlay = new Window { Title = "AI 教练 · 伤害路线", Width=410, Height=240, Topmost=true,
            Opacity=.92, Content=new ScrollViewer { Content=_message } };
        _overlay.Closed += (_, _) =>
        {
            if (_overlay?.Content is ScrollViewer sc) sc.Content = null;
            _overlay=null;
        };
        _overlay.Show((Window)TopLevel.GetTopLevel(this)!);
    }
    private async Task Show(TextBlock box, string cmd)
    {
        try { box.Text = await CoachProcess.Run(cmd, Query.Text ?? ""); }
        catch (Exception ex) { box.Text = ex.Message; }
    }
    private async void Lookup(object? s, RoutedEventArgs e) => await Show(Results,"lookup");
    private async void Opponent(object? s, RoutedEventArgs e) => await Show(Results,"opponent");
    private async void Review(object? s, RoutedEventArgs e) => await Show(Log,"review");
}
