using System;
using System.IO;
using System.IO.Compression;
using System.Windows.Forms;
using System.Security.Cryptography;
using System.Diagnostics;
using System.Reflection;
using System.Threading.Tasks;

[assembly: AssemblyCompany("Small Lizard Studio")]
[assembly: AssemblyProduct("스토리닷")]
[assembly: AssemblyTitle("스토리닷 설치")]
[assembly: AssemblyFileVersion("@VERSION@.0")]

class Setup {
    const string version="@VERSION@", expected="@SHA256@";
    static string Install(string root, string menu, bool desktop) {
        Directory.CreateDirectory(root);
        string stage=Path.Combine(root,"new-"+Guid.NewGuid().ToString("N").Substring(0,8));
        Directory.CreateDirectory(stage);
        using (Stream payload=Assembly.GetExecutingAssembly().GetManifestResourceStream("Payload"))
        using (SHA256 hash=SHA256.Create()) {
            string actual=BitConverter.ToString(hash.ComputeHash(payload)).Replace("-","").ToLowerInvariant();
            if(actual!=expected)throw new InvalidDataException("파일 확인에 실패했습니다. 설치 파일을 다시 받으세요.");
            payload.Position=0;
            using (ZipArchive zip=new ZipArchive(payload,ZipArchiveMode.Read)){
                foreach(ZipArchiveEntry file in zip.Entries){
                    string prefix="StoryDot-"+version+"-Windows-x64/";
                    if(!file.FullName.StartsWith(prefix,StringComparison.Ordinal))throw new InvalidDataException();
                    string dest=Path.GetFullPath(Path.Combine(stage,file.FullName.Substring(prefix.Length)));
                    if(!dest.StartsWith(stage+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))throw new InvalidDataException();
                    Directory.CreateDirectory(Path.GetDirectoryName(dest));
                    file.ExtractToFile(dest);
                }
            }
        }
        string dir=Path.Combine(root,version);
        if(Directory.Exists(dir))dir+="-"+Guid.NewGuid().ToString("N").Substring(0,6);
        Directory.Move(stage,dir);
        Directory.CreateDirectory(menu);
        Shortcut(menu,dir);
        if(desktop)Shortcut(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),dir);
        return dir;
    }
    static void Shortcut(string folder,string dir){
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        string link=Path.Combine(folder,"스토리닷.lnk");
        dynamic s=shell.CreateShortcut(link);
        s.TargetPath=Path.Combine(dir,@"runtime\pythonw.exe");
        s.Arguments="-B -X utf8 \""+Path.Combine(dir,"app.py")+"\"";
        s.WorkingDirectory=dir;s.Description="스토리닷 웹소설 집필실";s.Save();
        if(!File.Exists(link) || !File.Exists(shell.CreateShortcut(link).TargetPath))throw new IOException("시작 메뉴 바로 가기를 확인하세요.");
    }
    [STAThread] static int Main(string[] args){
        if(args.Length==1 && args[0]=="--verify"){
            string test=Path.Combine(Path.GetTempPath(),"스토리닷 검사 "+Guid.NewGuid().ToString("N").Substring(0,8));
            try {
                string dir=Install(test,Path.Combine(test,"링크"),false);
                foreach(string scale in new[]{"1.25","1.5"}){
                    foreach(string phase in new[]{"write","read"}){
                        var p=new ProcessStartInfo(Path.Combine(dir,@"runtime\python.exe"));
                        p.WorkingDirectory=dir;p.UseShellExecute=false;p.CreateNoWindow=true;
                        p.EnvironmentVariables.Clear();
                        foreach(string key in new[]{"SystemRoot","WINDIR","TEMP","TMP"})p.EnvironmentVariables[key]=Environment.GetEnvironmentVariable(key);
                        p.EnvironmentVariables["PATH"]=Environment.SystemDirectory;
                        foreach(string key in new[]{"LOCALAPPDATA","APPDATA","USERPROFILE","MOONFOREST_HOME"})p.EnvironmentVariables[key]=Path.Combine(test,"새 서재"+scale);
                        p.EnvironmentVariables["QT_QPA_PLATFORM"]="offscreen";p.EnvironmentVariables["QT_SCALE_FACTOR"]=scale;
                        p.Arguments="-B -X utf8 -c \"import app,safety; a=app.app(); s=app.Library(); w=app.Window(s); w.show(); a.processEvents(); "+
                            (phase=="write"?"w.openEp(s.newbook('설치 확인')); w.editor.setPlainText('한글 원고'); assert w.flush(); s.put('last',w.eid); s.backup(s.home/'원고.sqlite3')":"assert w.editor.toPlainText()=='한글 원고'; assert safety.trial_restore(s.home/'원고.sqlite3')[0]>=2")+
                            "; assert w.close()\"";
                        using(Process child=Process.Start(p)){
                            if(!child.WaitForExit(40000))return 8;
                            if(child.ExitCode!=0)return phase=="read"?7:6;
                        }
                    }
                }
                return 0;
            }catch(Exception){return 5;}
            finally{try{Directory.Delete(test,true);}catch{}}
        }
        Application.EnableVisualStyles();
        var w=new Form{Text="스토리닷 "+version+" 설치",Width=470,Height=240,StartPosition=FormStartPosition.CenterScreen,MaximizeBox=false,FormBorderStyle=FormBorderStyle.FixedDialog};
        var label=new Label{Left=24,Top=14,Width=410,Height=64,Text="제작  Small Lizard Studio\n현재 Windows 사용자에게 설치합니다.\n시작 메뉴에 등록하며 기존 원고와 백업은 그대로 유지합니다."};
        var desktop=new CheckBox{Left=24,Top=80,Width=390,Text="바탕 화면에 바로 가기 만들기"};
        var launch=new CheckBox{Left=24,Top=108,Width=390,Text="설치 후 스토리닷 열기",Checked=true};
        var button=new Button{Left=305,Top=147,Width=116,Height=35,Text="설치"};
        w.Controls.AddRange(new Control[]{label,desktop,launch,button});
        w.FormClosing+=(sender,e)=>{if(!button.Enabled)e.Cancel=true;};
        button.Click+=async (sender,e)=>{
            bool make=desktop.Checked;
            button.Enabled=desktop.Enabled=launch.Enabled=false;label.Text="설치 파일을 확인하고 있습니다. 잠시 기다려 주세요.";
            try{
                string root=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","StoryDot");
                string dir=await Task.Run(()=>Install(root,Environment.GetFolderPath(Environment.SpecialFolder.Programs),make));
                if(launch.Checked)Process.Start(new ProcessStartInfo(Path.Combine(dir,@"runtime\pythonw.exe"),"-B -X utf8 \""+Path.Combine(dir,"app.py")+"\""){WorkingDirectory=dir,UseShellExecute=false});
                else MessageBox.Show("설치했습니다. 시작 메뉴에서 스토리닷을 여세요.");
                button.Enabled=true;w.Close();
            }catch(Exception ex){
                label.Text="설치 또는 실행을 마치지 못했습니다. 설치 경로와 여유 공간을 확인하세요.";
                MessageBox.Show(ex.Message);button.Enabled=desktop.Enabled=launch.Enabled=true;
            }
        };
        Application.Run(w);return 0;
    }
}
