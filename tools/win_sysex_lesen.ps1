# Belegung der MK1 (Firmware ab v7) per SysEx lesen - nur LESEN (Befehl 2 ist fest eingebaut, Schreiben geht hiermit nicht).
# Windows PowerShell, WinMM. Aufruf: powershell -ExecutionPolicy Bypass -File tools\win_sysex_lesen.ps1 [-Name 'Maschine MK1'] [-Datei out.bin]
param([string]$Name = 'Maschine MK1', [string]$Datei = '')

Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
using System.Threading;
public static class Mk1Sx {
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    public struct INCAPS { public ushort wMid, wPid; public uint v; [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string name; public uint sup; }
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    public struct OUTCAPS { public ushort wMid, wPid; public uint v; [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string name;
        public ushort tech, voices, notes, chmask; public uint sup; }
    [DllImport("winmm.dll")] static extern uint midiInGetNumDevs();
    [DllImport("winmm.dll")] static extern uint midiOutGetNumDevs();
    [DllImport("winmm.dll", CharSet = CharSet.Unicode)] static extern uint midiInGetDevCaps(UIntPtr id, out INCAPS c, uint sz);
    [DllImport("winmm.dll", CharSet = CharSet.Unicode)] static extern uint midiOutGetDevCaps(UIntPtr id, out OUTCAPS c, uint sz);
    [DllImport("winmm.dll")] static extern uint midiInOpen(out IntPtr h, uint id, IntPtr cb, IntPtr inst, uint flags);
    [DllImport("winmm.dll")] static extern uint midiInPrepareHeader(IntPtr h, IntPtr hdr, uint sz);
    [DllImport("winmm.dll")] static extern uint midiInUnprepareHeader(IntPtr h, IntPtr hdr, uint sz);
    [DllImport("winmm.dll")] static extern uint midiInAddBuffer(IntPtr h, IntPtr hdr, uint sz);
    [DllImport("winmm.dll")] static extern uint midiInStart(IntPtr h);
    [DllImport("winmm.dll")] static extern uint midiInReset(IntPtr h);
    [DllImport("winmm.dll")] static extern uint midiInClose(IntPtr h);
    [DllImport("winmm.dll")] static extern uint midiOutOpen(out IntPtr h, uint id, IntPtr cb, IntPtr inst, uint flags);
    [DllImport("winmm.dll")] static extern uint midiOutPrepareHeader(IntPtr h, IntPtr hdr, uint sz);
    [DllImport("winmm.dll")] static extern uint midiOutUnprepareHeader(IntPtr h, IntPtr hdr, uint sz);
    [DllImport("winmm.dll")] static extern uint midiOutLongMsg(IntPtr h, IntPtr hdr, uint sz);
    [DllImport("winmm.dll")] static extern uint midiOutClose(IntPtr h);
    const int HSZ = 120;                       // MIDIHDR (x64): lpData 0, dwBufferLength 8, dwBytesRecorded 12, dwFlags 24
    static IntPtr Hdr(IntPtr data, int n) {
        IntPtr h = Marshal.AllocHGlobal(HSZ);
        for (int i = 0; i < HSZ; i++) Marshal.WriteByte(h, i, 0);
        Marshal.WriteIntPtr(h, 0, data); Marshal.WriteInt32(h, 8, n);
        return h;
    }
    public static int Finde(string name, bool aus) {
        uint n = aus ? midiOutGetNumDevs() : midiInGetNumDevs();
        for (uint i = 0; i < n; i++) {
            string nm;
            if (aus) { OUTCAPS c; midiOutGetDevCaps((UIntPtr)i, out c, (uint)Marshal.SizeOf(typeof(OUTCAPS))); nm = c.name; }
            else { INCAPS c; midiInGetDevCaps((UIntPtr)i, out c, (uint)Marshal.SizeOf(typeof(INCAPS))); nm = c.name; }
            if (nm != null && nm.IndexOf(name, StringComparison.OrdinalIgnoreCase) >= 0) return (int)i;
        }
        return -1;
    }
    // Liest Seite 0..4: sendet F0 7D 4D 31 02 seite F7, wartet auf 71 Byte Antwort. Rueckgabe: Antwort oder null.
    public static byte[][] Lesen(int inId, int outId, int seiten, int ms, out string fehler) {
        fehler = null;
        IntPtr hi, ho; uint r;
        if ((r = midiInOpen(out hi, (uint)inId, IntPtr.Zero, IntPtr.Zero, 0)) != 0) { fehler = "midiInOpen " + r; return null; }
        if ((r = midiOutOpen(out ho, (uint)outId, IntPtr.Zero, IntPtr.Zero, 0)) != 0) { midiInClose(hi); fehler = "midiOutOpen " + r; return null; }
        byte[][] erg = new byte[seiten][];
        IntPtr ib = Marshal.AllocHGlobal(256), ihd = Hdr(ib, 256);
        IntPtr ob = Marshal.AllocHGlobal(16), ohd = Hdr(ob, 7);
        try {
            midiInStart(hi);
            for (int p = 0; p < seiten; p++) {
                Marshal.WriteInt32(ihd, 12, 0); Marshal.WriteInt32(ihd, 24, 0);
                midiInPrepareHeader(hi, ihd, HSZ); midiInAddBuffer(hi, ihd, HSZ);
                byte[] req = { 0xF0, 0x7D, 0x4D, 0x31, 0x02, (byte)p, 0xF7 };   // nur Befehl 2 = lesen
                Marshal.Copy(req, 0, ob, 7);
                Marshal.WriteInt32(ohd, 24, 0);
                midiOutPrepareHeader(ho, ohd, HSZ); midiOutLongMsg(ho, ohd, HSZ);
                int t = 0;
                while ((Marshal.ReadInt32(ohd, 24) & 1) == 0 && t < 1000) { Thread.Sleep(2); t += 2; }
                midiOutUnprepareHeader(ho, ohd, HSZ);
                t = 0;
                while ((Marshal.ReadInt32(ihd, 24) & 1) == 0 && t < ms) { Thread.Sleep(5); t += 5; }
                if ((Marshal.ReadInt32(ihd, 24) & 1) != 0) {
                    int n = Marshal.ReadInt32(ihd, 12);
                    erg[p] = new byte[n]; Marshal.Copy(ib, erg[p], 0, n);
                    midiInUnprepareHeader(hi, ihd, HSZ);
                } else {
                    midiInReset(hi); Thread.Sleep(20); midiInUnprepareHeader(hi, ihd, HSZ);
                }
            }
        } finally {
            midiInReset(hi); midiInClose(hi); midiOutClose(ho);
            Marshal.FreeHGlobal(ihd); Marshal.FreeHGlobal(ib); Marshal.FreeHGlobal(ohd); Marshal.FreeHGlobal(ob);
        }
        return erg;
    }
}
"@

$in = [Mk1Sx]::Finde($Name, $false); $out = [Mk1Sx]::Finde($Name, $true)
if ($in -lt 0 -or $out -lt 0) { Write-Output "MIDI-Port '$Name' nicht gefunden (Ein $in, Aus $out) - belegt ein anderes Programm ihn?"; exit 1 }
$f = $null
$seiten = [Mk1Sx]::Lesen($in, $out, 5, 2000, [ref]$f)
if ($f) { Write-Output "Fehler: $f"; exit 1 }
$alle = New-Object System.Collections.Generic.List[byte]
for ($p = 0; $p -lt 5; $p++) {
    $a = $seiten[$p]
    if ($null -eq $a) { Write-Output "Seite $p : keine Antwort"; continue }
    $ok = $a.Length -eq 71 -and $a[0] -eq 0xF0 -and $a[1] -eq 0x7D -and $a[2] -eq 0x4D -and $a[3] -eq 0x31 -and $a[4] -eq 2 -and $a[5] -eq $p -and $a[70] -eq 0xF7
    $d = for ($i = 0; $i -lt 32; $i++) { [byte](($a[6 + 2 * $i] -shl 4) -bor ($a[7 + 2 * $i] -band 15)) }
    if ($ok) { $alle.AddRange([byte[]]$d) }
    Write-Output ("Seite {0} : {1} Byte, {2}  {3}" -f $p, $a.Length, $(if ($ok) { 'ok' } else { 'FORMAT FALSCH' }), (($d | ForEach-Object { $_.ToString('X2') }) -join ' '))
}
if ($alle.Count -eq 160) {
    $s = 0; foreach ($b in $alle) { $s = ($s + $b) -band 255 }
    Write-Output ("Kennung {0:X2} {1:X2}, Summe {2} -> {3}" -f $alle[0], $alle[1], $s, $(if ($alle[0] -eq 0x4D -and $alle[1] -eq 1 -and $s -eq 0) { 'gueltige Belegung' } else { 'keine gueltige Belegung (Firmware nimmt Standard)' }))
    if ($Datei) { [IO.File]::WriteAllBytes($Datei, $alle.ToArray()); Write-Output "gespeichert: $Datei" }
}
