package dev.atof;

import java.nio.file.Path;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.TimeUnit;

/** Separate, explicitly selected Python deployment; never an EXE approval fallback. */
final class ApprovedPythonRuntime {
    private static final String PREFLIGHT="$ErrorActionPreference='Stop'; $b=$env:ATOF_PYTHON_SETUP_BUNDLE; $p=Get-ItemProperty -LiteralPath 'HKLM:\\Software\\Policies\\ATOF'; $exe=[string]$p.ApprovedPythonExecutable; $eh=[string]$p.ApprovedPythonExecutableSha256; $mh=[string]$p.ApprovedPythonBundleSha256; if(-not [IO.Path]::IsPathRooted($exe) -or [IO.Path]::GetFileName($exe) -ine 'python.exe' -or $eh -notmatch '^[0-9a-fA-F]{64}$' -or $mh -notmatch '^[0-9a-fA-F]{64}$'){throw 'Approved Python deployment policy missing'}; $m=Join-Path $b 'python-manifest.json'; $s=Join-Path $b 'bootstrap.py'; if((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ine $eh -or (Get-FileHash -LiteralPath $m -Algorithm SHA256).Hash -ine $mh){throw 'Python interpreter or release not approved'}; $data=Get-Content -LiteralPath $m -Raw | ConvertFrom-Json; if($data.schema -ne 'atof-python-bundle/1' -or (Get-FileHash -LiteralPath $s -Algorithm SHA256).Hash -ine $data.files.'bootstrap.py'.sha256){throw 'Python bootstrap integrity failed'}; [Console]::Write($exe)";
    private static String run(ProcessBuilder builder,int seconds) throws Exception {
        builder.directory(new java.io.File(System.getProperty("user.home")));
        // Redirect to a private temporary file to avoid a pipe deadlock.
        Path output=java.nio.file.Files.createTempFile("atof-python-",".log");
        try {
            Process process=builder.redirectErrorStream(true).redirectOutput(output.toFile()).start();
            try {
                if(!process.waitFor(seconds,TimeUnit.SECONDS))throw new IllegalStateException("Approved Python setup timed out");
                if(java.nio.file.Files.size(output)>65536)throw new IllegalStateException("Approved Python setup output exceeded limit");
                String result=java.nio.file.Files.readString(output,StandardCharsets.UTF_8);
                if(process.exitValue()!=0)throw new IllegalStateException("Approved Python setup blocked: "+result.substring(0,Math.min(1200,result.length())));
                return result.trim();
            } finally { if(process.isAlive())process.destroyForcibly(); }
        } finally {java.nio.file.Files.deleteIfExists(output);}
    }
    static boolean embeddedAvailable(){
        return java.nio.file.Files.isRegularFile(ManagedRuntime.bundledRuntime().resolveSibling("windows-embedded-x64").resolve("embedded-manifest.json"));
    }
    static ManagedRuntime.Install setupEmbedded() throws Exception {
        String arch=System.getProperty("os.arch").toLowerCase();
        if(!System.getProperty("os.name").startsWith("Windows")||!(arch.equals("amd64")||arch.equals("x86_64")))
            throw new IllegalStateException("Embedded Python requires Windows x64");
        if(ManagedRuntime.discover()!=null)throw new IllegalStateException("Existing runtime requires approved maintenance");
        Path runtime=ManagedRuntime.bundledRuntime().getParent(),bundle=runtime.resolve("windows-embedded-x64");
        String result=run(new ProcessBuilder("powershell.exe","-NoProfile","-NonInteractive","-File",
            runtime.resolve("embedded_setup.ps1").toString(),"-Bundle",bundle.toString()),480);
        var response=com.google.gson.JsonParser.parseString(result).getAsJsonObject();
        var installed=ManagedRuntime.discover();
        if(installed==null||installed.packaged()||!response.get("running").getAsBoolean()
           ||!installed.id().equals(response.getAsJsonObject("config").get("id").getAsString())
           ||installed.port()!=response.getAsJsonObject("config").get("port").getAsInt())
            throw new IllegalStateException("Embedded runtime identity mismatch");
        return ManagedRuntime.ensure(false);
    }
    static ManagedRuntime.Install setup() throws Exception {
        String arch=System.getProperty("os.arch").toLowerCase();
        if(!System.getProperty("os.name").startsWith("Windows")||!(arch.equals("amd64")||arch.equals("x86_64")))
            throw new IllegalStateException("Approved Python deployment requires Windows x64");
        var existing=ManagedRuntime.discover();
        if(existing!=null&&existing.packaged())throw new IllegalStateException("Python setup will not replace a standalone runtime");
        Path bundle=ManagedRuntime.bundledRuntime().resolveSibling("windows-python-x64");
        ProcessBuilder check=new ProcessBuilder("powershell.exe","-NoProfile","-NonInteractive","-Command",PREFLIGHT);
        check.environment().put("ATOF_PYTHON_SETUP_BUNDLE",bundle.toString());
        Path python=Path.of(run(check,30));
        if(!python.isAbsolute()||!python.getFileName().toString().equalsIgnoreCase("python.exe"))
            throw new IllegalStateException("Invalid approved Python interpreter");
        run(new ProcessBuilder(python.toString(),"-I",bundle.resolve("bootstrap.py").toString(),"--bundle",bundle.toString()),480);
        var installed=ManagedRuntime.discover();
        if(installed==null||installed.packaged()||"INCOMPLETE".equals(installed.state()))
            throw new IllegalStateException("Approved Python setup did not register a managed runtime");
        return installed.autostart()?ManagedRuntime.ensure(false):installed;
    }
}
