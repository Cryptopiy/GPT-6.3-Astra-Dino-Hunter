using System;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Linq;
using System.Text;
using System.Threading;
using System.Reflection;
using System.Diagnostics;
using System.Collections.Generic;
using System.Security.Cryptography;

internal static class Dino
{
    const string Tag = "v1.0.0";
    const string Site = "https://github.com/Cryptopiy/GPT-6.3-Astra-Dino-Hunter/releases/download/" + Tag + "/";
    static string folder = AppDomain.CurrentDomain.BaseDirectory;
    static string root, archives;
    static string[] args;
    static bool en;
    static bool Has(string flag) { return args.Contains(flag); }
    static string T(string ru, string english) { return en ? english : ru; }
    static void Say(string ru, string english) { Console.WriteLine(T(ru,english)); }
    static string PathIn(string dir, string filename)
    {
        string parent = Path.GetFullPath(dir).TrimEnd('\\') + "\\";
        string full = Path.GetFullPath(Path.Combine(parent, filename.Replace('/','\\')));
        if (!full.StartsWith(parent, StringComparison.OrdinalIgnoreCase) || filename.Contains(":"))
            throw new InvalidDataException(filename);
        return full;
    }
    class Item
    {
        public string Name, Hash;
        public long Size;
        public List<Item> Files = new List<Item>();
        public Item(string line)
        {
            var a = line.Split('\t');
            Name = a[0].TrimStart('+','='); Size = long.Parse(a[1]); Hash = a[2];
        }
        public string Disk { get { return PathIn(root, Name); } }
        public bool Valid(string path, bool hash)
        {
            var info = new FileInfo(path);
            if (!info.Exists || info.Length != Size) return false;
            if (!hash) return true;
            using (var f = File.OpenRead(path))
            using (var sha = SHA256.Create())
                return BitConverter.ToString(sha.ComputeHash(f)).Replace("-","").ToLowerInvariant() == Hash;
        }
        public void Check(string path)
        {
            if (!Valid(path, true)) throw new InvalidDataException(T("Не совпадает SHA-256 или размер файла ","File size or SHA-256 mismatch for ") + path);
        }
    }
    static void Transfer(Item zip,string tmp)
    {
        for (int attempt=0; ; ++attempt)
        {
            try
            {
                if (zip.Valid(tmp,true)) return;
                long from = File.Exists(tmp) ? new FileInfo(tmp).Length : 0;
                if (from >= zip.Size) from=0;
                var req = (HttpWebRequest)WebRequest.Create(Site + zip.Name);
                req.UserAgent = "DinoHunter/" + Tag;
                req.Timeout=60000; req.ReadWriteTimeout=90000;
                if (from>0) req.AddRange(from);
                using (var res = (HttpWebResponse)req.GetResponse())
                {
                    if (res.ResponseUri.Scheme != "https") throw new InvalidDataException("HTTPS");
                    if (res.StatusCode != HttpStatusCode.PartialContent) from=0;
                    using (var stream=res.GetResponseStream())
                    using (var output=File.Open(tmp,from==0?FileMode.Create:FileMode.Append,FileAccess.Write,FileShare.None))
                    {
                        byte[] buf = new byte[262144]; int n; long last=-1;
                        while ((n=stream.Read(buf,0,buf.Length))>0)
                        {
                            if (output.Position + n > zip.Size) throw new InvalidDataException(zip.Name);
                            output.Write(buf,0,n);
                            long now=output.Position*100/zip.Size;
                            if (now!=last) Console.Write("\r  {0}  {1,3}%  ",zip.Name,last=now);
                        }
                        Console.WriteLine();
                    }
                }
                zip.Check(tmp);
                return;
            }
            catch (Exception e)
            {
                if (attempt>=3) throw;
                Console.WriteLine(e.Message);
                Say("Повтор загрузки…", "Retrying…"); Thread.Sleep(2000*(attempt+1));
            }
        }
    }
    static void Commit(Item item, string tmp)
    {
        item.Check(tmp);
        if (File.Exists(item.Disk)) File.Replace(tmp,item.Disk,null);
        else File.Move(tmp,item.Disk);
    }
    static void Unpack(Item zip, List<Item> missing)
    {
        string path=PathIn(archives,zip.Name);
        bool auto=!File.Exists(path);
        if (auto)
        {
            if (Has("--offline")) throw new FileNotFoundException(path);
            string cache=PathIn(root,".dino/" + Tag);
            Directory.CreateDirectory(cache);
            path=PathIn(cache,zip.Name + ".download");
            Transfer(zip,path);
        }
        else zip.Check(path);
        using (var z=ZipFile.OpenRead(path))
        {
            foreach (var item in missing)
            {
                var entry=z.GetEntry(item.Name);
                if (entry==null || entry.Length!=item.Size) throw new InvalidDataException(item.Name);
                Directory.CreateDirectory(Path.GetDirectoryName(item.Disk));
                string tmp=item.Disk+".dino-install";
                using (var input=entry.Open())
                using (var output=File.Create(tmp)) input.CopyTo(output);
                Commit(item,tmp);
            }
        }
        if (auto) File.Delete(path);
    }
    static void Install(string list, bool play)
    {
        var zips=new List<Item>();
        var merged=new List<Item>();
        using (var reader = new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream(list+".tsv")))
        {
            string line;
            while ((line=reader.ReadLine())!=null)
            {
                if (line.Length==0) continue;
                if (line[0]=='=') merged.Add(new Item(line));
                else if (line[0]=='+') zips.Last().Files.Add(new Item(line));
                else zips.Add(new Item(line));
            }
        }
        bool verify=Has("--verify"), repair=Has("--repair");
        var done=merged.Where(x=>x.Valid(x.Disk, verify||repair)).ToList();
        int i=0;
        foreach (var zip in zips)
        {
            ++i;
            var missing=new List<Item>();
            foreach (var item in zip.Files)
            {
                if (done.Any(x=>item.Name.StartsWith(x.Name+".part",StringComparison.Ordinal))) continue;
                bool binary = item.Name.EndsWith(".exe",StringComparison.OrdinalIgnoreCase) || item.Name.EndsWith(".dll",StringComparison.OrdinalIgnoreCase);
                if (item.Valid(item.Disk,verify||repair||binary||!play)) continue;
                if (verify) throw new InvalidDataException(item.Disk);
                if (File.Exists(item.Disk) && !repair)
                    throw new IOException(T("Изменённый файл сохранён. Для замены используйте --repair после резервного копирования. ","Modified file kept. Back it up before using --repair to replace it. ")+item.Disk);
                missing.Add(item);
            }
            if (missing.Count==0) continue;
            Console.WriteLine("[{0}/{1}] {2}  {3:0.0} MB",i,zips.Count,zip.Name,zip.Size/1000000.0);
            Unpack(zip,missing);
        }
        foreach (var m in merged)
        {
            var parts=zips.SelectMany(z=>z.Files).Where(x=>x.Name.StartsWith(m.Name+".part",StringComparison.Ordinal)).OrderBy(x=>x.Name,StringComparer.Ordinal).ToList();
            if (!done.Contains(m))
            {
                if (verify) throw new InvalidDataException(m.Disk);
                if (!repair && File.Exists(m.Disk)) throw new IOException(m.Disk+"  --repair");
                Say("Собираю архив игры…","Joining game data…");
                string tmp=m.Disk+".dino-install";
                using (var dst=File.Create(tmp))
                    foreach (var part in parts) using(var src=File.OpenRead(part.Disk)) src.CopyTo(dst);
                Commit(m,tmp);
                foreach(var part in parts) File.Delete(part.Disk);
            }
        }
        Console.WriteLine(list+"  OK");
    }
    static string Choice(params string[] values)
    {
        while(true)
        {
            Console.Write("> ");
            string s=Console.ReadLine();
            if (s==null) throw new EndOfStreamException();
            if (values.Contains(s.Trim())) return s.Trim();
        }
    }
    static void Run()
    {
        ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
        Console.OutputEncoding = new UTF8Encoding(false);
        Console.WriteLine("DINO HUNTER   /   Cryptopiy   /   " + Tag);
        Console.WriteLine("https://www.youtube.com/@cryptopiy_\n");
        en=Has("--en");
        if (!en && !Has("--ru")) {Console.WriteLine("1  Русский\n2  English"); en=Choice("1","2")=="2";}
        archives=folder;
        foreach(var arg in args) if(arg.StartsWith("--archives=")) archives=Path.GetFullPath(arg.Substring(11));
#if PROJECTS
        Say("Исходные материалы · до 32 ГБ + место для сборки", "Project data · up to 32 GB plus space to build");
        if (!Directory.Exists(PathIn(folder,"Game-24h/Source")) || !Directory.Exists(PathIn(folder,"Game-48h/DinoHunter/Source")))
            throw new IOException(T("Сначала распакуйте весь ZIP репозитория.","Extract the complete repository ZIP first."));
        string choice=Has("--24")?"1":Has("--48")?"2":Has("--all")?"3":null;
        if(choice==null)
        {
            Say("1  Только 24h\n2  Только 48h\n3  Оба проекта","1  24h only\n2  48h only\n3  Both projects");
            choice=Choice("1","2","3");
        }
        foreach(string edition in new[]{"24h","48h"})
        {
            if(choice!="3" && (choice=="1")!=(edition=="24h")) continue;
            root=PathIn(folder,"Game-"+edition);
            foreach(string k in new[]{"content","assets","art","clips"})
                if (!Has("--content-only") || k=="content") Install(edition+"-"+k,false);
        }
        Say("Готово. Инструкции в README.md.","Done. See README.md for instructions.");
#else
#if GAME24
        string edition="24h";
        string lang=en?"-Lang=en":"-Lang=ru";
        Say("24 ч · первая загрузка 3,42 ГБ · освободите 8 ГБ","24h · initial download 3.42 GB · allow 8 GB of free space");
#else
        string edition="48h";
        string lang=en?"-English":"";
        Say("48 ч · первая загрузка 5,27 ГБ · освободите 7 ГБ","48h · initial download 5.27 GB · allow 7 GB of free space");
#endif
        string name="Game-"+edition;
        root=String.Equals(new DirectoryInfo(folder).Name,name,StringComparison.OrdinalIgnoreCase)?folder:PathIn(folder,name);
        Install(edition+"-play",true);
        if(Has("--verify")||Has("--install-only")) return;
        string exe=PathIn(root,"Build/Windows/DinoHunter.exe");
        Say("Запуск игры…","Starting game…");
        Process.Start(new ProcessStartInfo(exe,lang){ WorkingDirectory=Path.GetDirectoryName(exe), UseShellExecute=false });
#endif
    }
    public static int Main(string[] argv)
    {
        args=argv;
        try { Run(); return 0; }
        catch(Exception e)
        {
            Console.Error.WriteLine("\n"+e.Message);
            Say("Проверьте свободное место и доступ к GitHub. Повторный запуск продолжит установку.","Check disk space and GitHub access. Run again to resume installation.");
            if(!Has("--en") && !Has("--ru")) { Say("Нажмите Enter.","Press Enter."); Console.ReadLine(); }
            return 1;
        }
    }
}
