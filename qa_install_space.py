"""Check the installer form with a real payload and isolated space failures.
Usage: runtime/python.exe -B -X utf8 qa_install_space.py path/to/dist
"""
import os,math,subprocess,tempfile,sys,zipfile,shutil
from pathlib import Path

checks=r'''
 if(multiple){
    if(choices.Count!=2||!reuse.Checked||slots.Bottom>=storage.Top||location.Bottom>=slots.Top)return 31;
    var linked=Path.Combine(root,"Current");
    bool known=args[0]=="linked"||args[0]=="pending";
    if(known){
        if(!button.Enabled||active!=linked||location.Text!=linked)return 32;
    }else if(active!=null||button.Enabled||slots.SelectedIndex!=0)return 33;
    for(int i=1;i<=choices.Count;i++){
        slots.SelectedIndex=i;
        if(!button.Enabled||active!=choices[i-1]||location.Text!=active)return 34;
    }
    slots.SelectedIndex=0;
    if(button.Enabled)return 35;
    other.Checked=true;
    if(!button.Enabled||slots.Enabled||location.Text!=fresh)return 36;
    reuse.Checked=true;
    if(button.Enabled||!slots.Enabled)return 37;
    Console.WriteLine("PASS duplicate installations "+args[0]+" default and explicit selection");
    return 0;
 }
 if(args.Length!=0)return 38;
 if(!button.Enabled||!required.Text.Contains("16 MB")||!capacity.Text.Contains("사용 가능"))return 11;
 if(RequiredBytes(4096)!=@MIN4@L||RequiredBytes(65536)!=@MIN64@L)return 12;
 Console.WriteLine("PASS rounded payload + reserve 4K and 64K, "+required.Text);
 Console.WriteLine(ComputerSpace());
 var actual=ReadSpace(root);
 var original=fresh;
 foreach(DriveInfo disk in DriveInfo.GetDrives()){
    if(disk.DriveType!=DriveType.Fixed||!disk.IsReady)continue;
    fresh=Path.Combine(disk.Name,"StoryDot","Current");refresh();
    var info=ReadSpace(Path.GetDirectoryName(fresh));
    if(!capacity.Text.StartsWith(disk.Name.TrimEnd('\\')+" ")||info.total!=(ulong)disk.TotalSize||
       Math.Abs((long)info.available-disk.AvailableFreeSpace)>67108864L)return 13;
    Console.WriteLine("PASS selected "+capacity.Text);
 }
 fresh=original;refresh();
 Action<string> capture=filename=>{
    using(var img=new System.Drawing.Bitmap(w.ClientSize.Width,w.ClientSize.Height))
    using(var panel=new Panel{Size=w.ClientSize}){
       while(w.Controls.Count>0)panel.Controls.Add(w.Controls[0]);
       panel.CreateControl();panel.DrawToBitmap(img,new System.Drawing.Rectangle(0,0,img.Width,img.Height));
       img.Save(Path.Combine(Environment.CurrentDirectory,filename+".png"));
       while(panel.Controls.Count>0)w.Controls.Add(panel.Controls[0]);
    }
 };
 capture("fresh");
 ulong minimum=actual.needed;
 testSpace=new Space{available=minimum,total=actual.total,volume=actual.volume,needed=minimum};
 checkSpace();
 if(!button.Enabled||!status.Text.Contains("설치 가능"))return 14;
 testSpace.available=minimum-1;checkSpace();
 if(button.Enabled||!status.Text.Contains("1 MB 부족"))return 15;
 testSpace.available=20*MB;checkSpace();capture("low");
 if(button.Enabled)return 16;
 string work=Path.Combine(Environment.CurrentDirectory,"old","StoryDot");
 string candidate=Path.Combine(work,"Current");
 if(Directory.Exists(work))return 17;
 try{InstallFiles(work,candidate,null);return 18;}catch(IOException ex){if((ex.HResult&65535)!=112)return 19;}
 if(Directory.Exists(work))return 20;
 Directory.CreateDirectory(work);
 string old=Directory.CreateDirectory(candidate+pending).FullName;
 File.WriteAllText(Path.Combine(old,"user.txt"),"original");
 try{InstallFiles(work,null,null);return 21;}catch(IOException ex){if((ex.HResult&65535)!=112)return 22;}
 if(File.Exists(Path.Combine(work,".setup.lock"))||File.ReadAllText(Path.Combine(old,"user.txt"))!="original")return 23;
 Console.WriteLine("PASS exact threshold, 1 byte short, no folder, lock or recovery writes");
 testSpace.available=minimum+1;checkSpace();
 if(!button.Enabled)return 24;
 testSpace.available=0;
 try{InstallForUser(root,menu,desktopDir,false,false,fresh,null);return 25;}catch(IOException ex){if((ex.HResult&65535)!=112)return 26;}
 if(Directory.Exists(menu)||Directory.Exists(desktopDir))return 27;
 testUnavailable=true;checkSpace();
 if(button.Enabled||capacity.Text!=""||status.Text=="")return 28;
 testUnavailable=false;testSpace=null;
 typeof(Button).GetMethod("OnClick",BindingFlags.Instance|BindingFlags.NonPublic).Invoke(reload,new object[]{EventArgs.Empty});
 if(!button.Enabled||!capacity.Text.StartsWith(actual.volume.TrimEnd('\\')))return 29;
 Console.WriteLine("PASS free-space drop before elevation, unavailable drive and refresh");
 return 0;
'''

if __name__=='__main__':
    dist=Path(sys.argv[1]).resolve()
    archive=next(dist.glob('*Windows-x64.zip'))
    with zipfile.ZipFile(archive) as z:
        for unit,key in [(4096,'@MIN4@'),(65536,'@MIN64@')]:
            size=sum(math.ceil(entry.file_size/unit)*unit for entry in z.infolist())
            checks=checks.replace(key,str((math.ceil(size/2**20)+16)*2**20))
    code=Path('installer/Setup.cs').read_text('utf8').replace('@VERSION@',archive.name.split('-')[1])
    for special in ['LocalApplicationData','DesktopDirectory','Programs']:
        code=code.replace('Environment.GetFolderPath(Environment.SpecialFolder.'+special+')',
                          'Path.Combine(Environment.CurrentDirectory,"'+special+'")')
    code=code.replace('static Space ReadSpace(string target){','''static Space testSpace;
    static bool testUnavailable;
    static Space ReadSpace(string target){
        if(testUnavailable)throw new IOException();
        if(testSpace!=null)return testSpace;''')
    code=code.replace('Application.Run(w);return 0;',checks)
    code=code.replace('static void Extract(string stage){','static void Extract(string stage){throw new Exception("unexpected install");}\n    static void Unused(string stage){')
    code=code.replace('using(var worker=Process.Start(info)){worker.WaitForExit();result=worker.ExitCode;}',
                      'throw new Exception("unexpected elevation");')
    assert 'Application.Run(w)' not in code and 'Process.Start(info)' not in code and 'testUnavailable=true' in code
    dest=Path('cache/qa-space').resolve()
    dest.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        tmp=Path(tmp)
        src=tmp/'test.cs'
        src.write_text(code,'utf-8-sig')
        exe=tmp/'test.exe'
        csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
        subprocess.run([str(csc),'/nologo','/platform:x64','/r:System.Windows.Forms.dll','/r:System.Drawing.dll',
                        '/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll','/r:Microsoft.CSharp.dll',
                        f'/resource:{archive},Payload',f'/out:{exe}',str(src)],check=True)
        subprocess.run([str(exe)],cwd=tmp,check=True,timeout=30)
        for shot in ['fresh.png','low.png']:shutil.copyfile(tmp/shot,dest/shot)
        root=tmp/'LocalApplicationData/Programs/StoryDot'
        menu=tmp/'Programs'
        menu.mkdir()
        for leaf in ('0.7.0','Current'):
            slot=root/leaf
            (slot/'runtime').mkdir(parents=True)
            for item in ('runtime/python.exe','runtime/pythonw.exe','app.py','스토리닷 실행.cmd','distribution.json'):
                (slot/item).touch()
            (slot/'forest.py').write_text("VERSION='0.7.0'")
        (slot/'StoryDot.install').write_text('StoryDot 0.7.0')
        def probe(mode):
            subprocess.run([str(exe),mode],cwd=tmp,check=True,timeout=20)
        def shortcut(leaf,number=''):
            link=menu/('스토리닷'+number+'.lnk')
            subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',
                '$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:QA_LINK);'
                r'$s.TargetPath=Join-Path $env:QA_APP "runtime\pythonw.exe";'
                '$s.Arguments=Join-Path $env:QA_APP "app.py";$s.Save()'],
                env=dict(os.environ,QA_LINK=str(link),QA_APP=str(root/leaf)),check=True)
        probe('missing')
        shortcut('Current')
        for other in ('0.7.0','Current'):
            os.utime(root/other,(1500000000,1500000000))
            os.utime(root/('Current' if other=='0.7.0' else '0.7.0'),(1650000000,1650000000))
            probe('linked')
        slot.rename(root/'Current.storydot-updating')
        probe('pending')
        (root/'Current.storydot-updating').rename(slot)
        shortcut('0.7.0',' (2)')
        probe('conflicting')
        shortcut('Current-abcdef')
        shortcut('Current-fedcba',' (2)')
        probe('stale')
