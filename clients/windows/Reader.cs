// Builds against the .NET Framework 4.8 inbox libraries on Windows 10/11.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Runtime.InteropServices;
using System.Runtime.Serialization;
using System.Runtime.Serialization.Json;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

namespace LanReader
{
    internal sealed class Settings
    {
        public readonly string Address;
        public readonly string Key;
        public readonly decimal Speed;

        public Settings(string address, string key, decimal speed)
        {
            Uri server;
            if (!Uri.TryCreate(address.Trim(), UriKind.Absolute, out server) ||
                (server.Scheme != "http" && server.Scheme != "https") ||
                server.UserInfo != "" || server.Query != "" || server.Fragment != "" ||
                server.AbsolutePath != "/")
                throw new ArgumentException("Enter a server address such as http://tts.local:8000");
            Address = server.GetLeftPart(UriPartial.Authority);
            Key = key.Trim();
            if (Key.Length == 0 || Key.Length > 512 || Array.Exists(Key.ToCharArray(), c => c <= 32 || c >= 127))
                throw new ArgumentException("Paste the API key printed by the Pi installer.");
            if (speed < 0.75m || speed > 1.50m)
                throw new ArgumentException("Choose a speed from 0.75 to 1.50.");
            Speed = speed;
        }

        private static readonly string FileName = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "LanReader", "settings.dat");

        public void Save()
        {
            Directory.CreateDirectory(Path.GetDirectoryName(FileName));
            var bytes = Encoding.UTF8.GetBytes(Address + "\n" + Key + "\n" + Speed.ToString(CultureInfo.InvariantCulture));
            File.WriteAllBytes(FileName, ProtectedData.Protect(bytes, null, DataProtectionScope.CurrentUser));
        }

        public static Settings Load()
        {
            if (!File.Exists(FileName)) return null;
            var bytes = ProtectedData.Unprotect(File.ReadAllBytes(FileName), null, DataProtectionScope.CurrentUser);
            string[] fields = Encoding.UTF8.GetString(bytes).Split('\n');
            return new Settings(fields[0], fields[1], decimal.Parse(fields[2], CultureInfo.InvariantCulture));
        }
    }

    [DataContract]
    internal sealed class Speech
    {
        [DataMember] public string input;
        [DataMember] public decimal speed;
        [DataMember] public string response_format = "wav";

        // Prefer a short first sentence for fast startup and longer subsequent chunks.
        public static List<string> Split(string text)
        {
            if (String.IsNullOrWhiteSpace(text)) throw new ArgumentException("No text to read.");
            if (text.Length > 100000) throw new ArgumentException("Choose up to 100,000 characters.");
            var result = new List<string>();
            for (int start = 0, end; start < text.Length; start = end)
            {
                int size = result.Count == 0 ? 155 : 310;
                end = Math.Min(start + size, text.Length);
                if (end < text.Length)
                {
                    int space = -1;
                    for (int i = end; i > start + size / 4; i--)
                    {
                        if (!Char.IsWhiteSpace(text[i])) continue;
                        if (space == -1) space = i;
                        if (text[i] == '\n' || ".!?;".IndexOf(text[i - 1]) >= 0)
                        {
                            space = i;
                            break;
                        }
                    }
                    if (space != -1) end = space;
                    if (Char.IsHighSurrogate(text[end - 1])) end--;
                }
                var chunk = text.Substring(start, end - start).Trim();
                if (chunk.Length > 0) result.Add(chunk);
                while (end < text.Length && Char.IsWhiteSpace(text[end])) end++;
            }
            return result;
        }

        private static readonly HttpClient Http = new HttpClient(new HttpClientHandler {
            AllowAutoRedirect = false, UseProxy = false, UseCookies = false
        }) { Timeout = TimeSpan.FromSeconds(120), MaxResponseContentBufferSize = 16 * 1024 * 1024 };

        public static async Task<byte[]> Fetch(Settings config, string text, CancellationToken token)
        {
            byte[] body;
            using (var mem = new MemoryStream())
            {
                new DataContractJsonSerializer(typeof(Speech)).WriteObject(mem,
                    new Speech { input = text, speed = config.Speed });
                body = mem.ToArray();
            }
            for (int attempt = 0; ; attempt++)
            {
                token.ThrowIfCancellationRequested();
                using (var request = new HttpRequestMessage(HttpMethod.Post, config.Address + "/v1/audio/speech"))
                {
                    request.Content = new ByteArrayContent(body);
                    request.Content.Headers.ContentType = new MediaTypeHeaderValue("application/json");
                    request.Headers.Authorization = new AuthenticationHeaderValue("Bearer", config.Key);
                    request.Headers.ExpectContinue = false;
                    using (var response = await Http.SendAsync(request, token).ConfigureAwait(false))
                    {
                        int status = (int)response.StatusCode;
                        if (status == 200)
                        {
                            byte[] audio = await response.Content.ReadAsByteArrayAsync().ConfigureAwait(false);
                            Wave.Validate(audio);
                            return audio;
                        }
                        if (status == 401 || status == 403)
                            throw new InvalidOperationException("Access denied. Check your API key and network.");
                        if (status == 422)
                            throw new InvalidOperationException("The Pi could not read this part. Try a shorter passage with words.");
                        if (status != 429 && status != 503)
                            throw new InvalidOperationException("The speech request failed (HTTP " + status + ").");
                        if (attempt >= 3)
                            throw new InvalidOperationException("The Pi is busy. Please try again shortly.");
                    }
                }
                await Task.Delay(600 << attempt, token).ConfigureAwait(false);
            }
        }
    }

    // Play a single PCM buffer on the default Windows device. No audio files on disk.
    internal sealed class Wave
    {
        [StructLayout(LayoutKind.Sequential, Pack = 2)]
        struct WaveFormat
        {
            public ushort Tag, Channels;
            public uint Rate, ByteRate;
            public ushort Align, Bits, Extra;
        }

        [StructLayout(LayoutKind.Sequential)]
        struct WaveHeader
        {
            public IntPtr Samples;
            public uint Length, Recorded;
            public UIntPtr User;
            public uint Flags, Loops;
            public IntPtr Next;
            public UIntPtr Reserved;
        }

        [DllImport("winmm.dll")] static extern uint waveOutOpen(out IntPtr device, uint id,
            ref WaveFormat format, IntPtr callback, IntPtr instance, uint flags);
        [DllImport("winmm.dll")] static extern uint waveOutPrepareHeader(IntPtr device, IntPtr hdr, uint size);
        [DllImport("winmm.dll")] static extern uint waveOutWrite(IntPtr device, IntPtr hdr, uint size);
        [DllImport("winmm.dll")] static extern uint waveOutUnprepareHeader(IntPtr device, IntPtr hdr, uint size);
        [DllImport("winmm.dll")] static extern uint waveOutPause(IntPtr device);
        [DllImport("winmm.dll")] static extern uint waveOutRestart(IntPtr device);
        [DllImport("winmm.dll")] static extern uint waveOutReset(IntPtr device);
        [DllImport("winmm.dll")] static extern uint waveOutClose(IntPtr device);

        // The Pi uses Python wave for mono signed 16-bit uncompressed WAV with a 44-byte header.
        public static void Validate(byte[] wav)
        {
            if (wav.Length < 46 || wav.Length % 2 != 0 ||
                Encoding.ASCII.GetString(wav, 0, 4) != "RIFF" ||
                Encoding.ASCII.GetString(wav, 8, 8) != "WAVEfmt " ||
                BitConverter.ToUInt32(wav, 16) != 16 ||
                BitConverter.ToUInt16(wav, 20) != 1 || BitConverter.ToUInt16(wav, 22) != 1 ||
                BitConverter.ToUInt32(wav, 24) < 8000 || BitConverter.ToUInt32(wav, 24) > 96000 ||
                BitConverter.ToUInt16(wav, 34) != 16 ||
                Encoding.ASCII.GetString(wav, 36, 4) != "data" ||
                BitConverter.ToUInt32(wav, 40) != wav.Length - 44)
                throw new InvalidDataException("The server returned an unsupported WAV file.");
        }

        static void Check(uint code)
        {
            if (code != 0)
                throw new InvalidOperationException("Check your Windows audio output (error " + code + ").");
        }

        static readonly object DeviceLock = new object();
        public volatile bool Paused;

        public void Play(byte[] wav, CancellationToken token)
        {
            lock (DeviceLock)
            {
                token.ThrowIfCancellationRequested();
                uint rate = BitConverter.ToUInt32(wav, 24);
                var format = new WaveFormat { Tag = 1, Channels = 1, Rate = rate, ByteRate = rate * 2,
                    Align = 2, Bits = 16 };
                uint size = (uint)Marshal.SizeOf(typeof(WaveHeader));
                int offset = Marshal.OffsetOf(typeof(WaveHeader), "Flags").ToInt32();
                IntPtr device;
                Check(waveOutOpen(out device, UInt32.MaxValue, ref format, IntPtr.Zero, IntPtr.Zero, 0));
                IntPtr header = IntPtr.Zero;
                GCHandle pinned = default(GCHandle);
                bool prepared = false;
                try
                {
                    header = Marshal.AllocHGlobal((int)size);
                    pinned = GCHandle.Alloc(wav, GCHandleType.Pinned);
                    Marshal.StructureToPtr(new WaveHeader { Samples = IntPtr.Add(pinned.AddrOfPinnedObject(), 44),
                        Length = (uint)(wav.Length - 44) }, header, false);
                    Check(waveOutPrepareHeader(device, header, size));
                    prepared = true;
                    while (Paused && !token.IsCancellationRequested) Thread.Sleep(25);
                    token.ThrowIfCancellationRequested();
                    Check(waveOutWrite(device, header, size));
                    bool paused = false;
                    while ((Marshal.ReadInt32(header, offset) & 1) == 0) // WHDR_DONE
                    {
                        token.ThrowIfCancellationRequested();
                        if (Paused != paused)
                        {
                            paused = Paused;
                            Check(paused ? waveOutPause(device) : waveOutRestart(device));
                        }
                        Thread.Sleep(25);
                    }
                }
                finally
                {
                    waveOutReset(device);
                    if (prepared) waveOutUnprepareHeader(device, header, size);
                    waveOutClose(device);
                    if (pinned.IsAllocated) pinned.Free();
                    if (header != IntPtr.Zero) Marshal.FreeHGlobal(header);
                }
            }
        }
    }
}
