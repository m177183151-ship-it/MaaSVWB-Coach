using Avalonia;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.Threading;
using System.Text.Json.Nodes;
using static MaaSVWB.Desktop.Views.CoachProcess;
namespace MaaSVWB.Desktop.Views;

public partial class TrainingView : UserControl
{
    private readonly DispatcherTimer _timer = new() { Interval=TimeSpan.FromSeconds(1) };
    private bool _running;
    private static readonly int[] Goals = [1000,10000,100000,1000000,10000000,0];
    public TrainingView()
    {
        InitializeComponent();
        _timer.Tick += (_,_)=> Refresh();
        AttachedToVisualTree += (_,_) => { VersionsList(); Refresh(); _timer.Start(); };
        DetachedFromVisualTree += (_,_) => _timer.Stop();
    }
    private void Refresh()
    {
        try
        {
            var d=Load("training.json");
            if (d==null) return;
            if (d["error"]!=null) { Status.Text=d["error"]!.ToString(); return; }
            int count=(int)d["session"]!, total=(int)d["total"]!, goal=(int)d["goal"]!;
            Progress.IsIndeterminate=goal==0 && (string?)d["phase"]=="训练中";
            Progress.Value=goal>0 ? (double)count/goal : 0;
            Status.Text=$"{d["phase"]}     累计 {total:N0} 局    本次 {count:N0} / {(goal==0?"持续":goal.ToString("N0"))}";
            Metrics.Text=$"{d["rate"]} 局/秒    剩余 {d["eta"]?.ToString() ?? "未知"} 秒    {d["workers"]} 进程    更新 {d["updates"]} 次\n"+
                $"设备 {d["device"]}    CPU {d["cpu"]}%    内存 {d["memory"]}%    显存 {d["gpu_mb"]?.ToString() ?? "—"} MB";
            var series=d["loss"]!.AsArray().Select(n=>(double)n!).ToArray();
            if (series.Length>0)
            {
                var low=series.Min();
                var range=Math.Max(.0001,series.Max()-low);
                Curve.Points=series.Select((v,i)=>new Point(i*378.0/Math.Max(1,series.Length-1),88-86*(v-low)/range)).ToList();
                Loss.Text=$"当前 {series.Last():F5}     区间 {low:F4} – {series.Max():F4}";
            }
            Evaluation.Text=d["evaluation"] is JsonObject results ?
                string.Join("\n",results.Select(pair=>{
                    var title=pair.Key switch {"random"=>"随机","greedy"=>"贪心","previous"=>"训练前",_=>"已选版本"};
                    var v=pair.Value!;
                    return $"{title}    {v["wins"]} 胜   {v["losses"]} 负   {v["draws"]} 平";
                })) : "训练结束后使用固定种子评估。";
        }
        catch (Exception ex) { Note.Text=ex.Message; }
    }
    private async void Start(object? sender,RoutedEventArgs e)
    {
        if (_running) { Note.Text="本次训练已启动。"; return; }
        try
        {
            _running=true;
            Note.Text="正在加载最近的训练断点…";
            await Run("train",Goals[Goal.SelectedIndex].ToString(),((int)(Workers.Value??0)).ToString());
            Note.Text="训练进程已退出，最后保存的断点可继续使用。";
            Refresh();
            VersionsList();
        }
        catch (Exception ex) { Note.Text=ex.Message; }
        finally { _running=false; }
    }
    private void Control(string cmd)
    {
        try
        {
            Directory.CreateDirectory(Home);
            File.WriteAllText(Path.Combine(Home,"control.txt"),cmd);
            Note.Text="已发送指令，训练进程会在批次边界处理。";
        }
        catch (Exception ex) { Note.Text=ex.Message; }
    }
    private void Pause(object? s,RoutedEventArgs e)=>Control("pause");
    private void Resume(object? s,RoutedEventArgs e)=>Control("resume");
    private void SaveModel(object? s,RoutedEventArgs e)=>Control("save");
    private void Stop(object? s,RoutedEventArgs e)=>Control("stop");
    private void VersionsList()
    {
        try
        {
            var folder=Directory.CreateDirectory(Path.Combine(Home,"models"));
            Versions.ItemsSource=folder.GetFiles("*.json").Select(f=>Path.GetFileNameWithoutExtension(f.Name))
                .Where(k=>int.TryParse(k,out _)).OrderByDescending(k=>int.Parse(k)).ToArray();
            Versions.SelectedIndex=0;
            Active.Text="模型管理    ·    当前排序  "+(Load("models/active.json")?["games"]?.ToString() ?? "规则优先，未启用模型");
        }
        catch (Exception ex) { Note.Text=ex.Message; }
    }
    private void RefreshVersions(object? s,RoutedEventArgs e)=>VersionsList();
    private async void SelectModel(object? s,RoutedEventArgs e)
    {
        if (Versions.SelectedItem is not string name) return;
        try { await Run("train","select",name); VersionsList(); }
        catch (Exception ex) { Note.Text=ex.Message; }
    }
    private void DisableModel(object? s,RoutedEventArgs e)
    {
        try { File.Delete(Path.Combine(Home,"models","active.json")); VersionsList(); }
        catch (Exception ex) { Note.Text=ex.Message; }
    }
}
