// Small app with every kind of control the tool has to handle; writes what really arrived to a log file.
using System; using System.IO; using System.Drawing; using System.Threading; using System.Windows.Forms; using System.Runtime.InteropServices;
class App : Form {
  [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int w, int hh, uint f);
  static string log; public static void Log(string s) { File.AppendAllText(log, s + "\n"); }
  protected override bool ShowWithoutActivation { get { return true; } }
  class Pad : Panel {
    protected override void WndProc(ref Message m) {
      if (m.Msg == 0x20E) App.Log("hwheel " + (short)((long)m.WParam >> 16)); if (m.Msg == 0x2A3) App.Log("leave"); base.WndProc(ref m); } }
  T Add<T>(T c, string name, int x, int y, int w, int h) where T : Control { c.Text = name; c.AccessibleName = name; c.SetBounds(x, y, w, h); Controls.Add(c); return c; }
  App(int x, int y, string title) {
    Text = title; StartPosition = FormStartPosition.Manual; SetBounds(x, y, 520, 420); KeyPreview = true;
    var a = Add(new TextBox(), "Erstes", 10, 10, 200, 22); a.Text = ""; var b = Add(new TextBox(), "Zweites", 10, 40, 200, 22); b.Text = "";
    var n = Add(new TextBox(), "Notiz", 10, 70, 200, 90); n.Multiline = true; n.MaxLength = 0; n.Text = "";
    Add(new Button(), "Speichern", 230, 10, 120, 26).Click += delegate { Log("click Speichern"); BackColor = BackColor == Color.LightGreen ? Color.LightBlue : Color.LightGreen; };
    Add(new Button(), "Tot", 230, 40, 120, 26);
    var c = Add(new CheckBox(), "Verankert", 230, 70, 120, 24); c.CheckedChanged += delegate { Log("check " + c.Checked); };
    var g = Add(new GroupBox(), "Gruppe", 230, 100, 130, 60); var gb = new Button { Text = "Innen", AccessibleName = "Innen", Bounds = new Rectangle(10, 20, 100, 26) }; g.Controls.Add(gb); gb.Click += delegate { Log("click Innen"); };
    var cb = Add(new ComboBox(), "Auswahl", 370, 10, 120, 24); cb.DropDownStyle = ComboBoxStyle.DropDownList; cb.Items.AddRange(new object[] { "Eins", "Zwei", "Drei" }); cb.SelectedIndexChanged += delegate { Log("combo " + cb.Text); };
    Add(new Button(), "Öffnen…", 370, 40, 120, 26).Click += delegate { using (var d = new OpenFileDialog()) Log("open " + (d.ShowDialog(this) == DialogResult.OK ? d.FileName : "-")); };
    Add(new Button(), "Sichern…", 370, 70, 120, 26).Click += delegate { using (var d = new SaveFileDialog { FileName = "vorschlag.txt" }) Log("save " + (d.ShowDialog(this) == DialogResult.OK ? d.FileName : "-")); };
    Add(new Button(), "Hänger", 370, 100, 120, 26).Click += delegate { Log("hang"); Thread.Sleep(3000); };
    int tries = 0; Add(new Button(), "Zäh", 370, 130, 120, 26).Click += delegate { if (++tries == 2) { var f = new Form { Text = "Endlich da", Bounds = new Rectangle(Left + 40, Top + 200, 200, 100), StartPosition = FormStartPosition.Manual, ShowInTaskbar = false }; f.Show(this); } };
    var p = Add(new Pad(), "", 10, 170, 480, 190); p.BackColor = Color.White;
    p.MouseDown += (s, e) => Log("down " + e.Button + " " + ModifierKeys + " " + e.X + "," + e.Y); p.MouseUp += (s, e) => Log("up " + e.Button + " " + e.X + "," + e.Y); p.MouseWheel += (s, e) => Log("wheel " + e.Delta);
    p.MouseDoubleClick += (s, e) => Log("double");
    p.ContextMenu = new ContextMenu(new[] { new MenuItem("Kopieren", delegate { Log("menu Kopieren"); }), new MenuItem("Löschen", delegate { Log("menu Löschen"); }) });
    KeyDown += (s, e) => Log("key " + e.KeyData);
    Shown += delegate { SetWindowPos(Handle, (IntPtr)1, 0, 0, 0, 0, 0x13); Log("ready " + IntPtr.Size * 8 + " " + Handle); };
  }
  [STAThread] static void Main(string[] a) { log = a[0]; Application.EnableVisualStyles(); Application.Run(new App(int.Parse(a[1]), int.Parse(a[2]), a[3])); }
}
