// Minimal JSON reader for the rule, case and topic files: objects become
// Dictionary<string, object>, arrays List<object>, numbers double. No dependencies, so the
// library drops into Unity or any .NET host unchanged.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;

namespace GameAi
{
    public static class Json
    {
        public static object Parse(string text)
        {
            int i = 0;
            object value = Value(text, ref i);
            Skip(text, ref i);
            if (i != text.Length) throw new FormatException("trailing data at " + i);
            return value;
        }

        public static Dictionary<string, object> Obj(object o, string key)
        {
            return (o as Dictionary<string, object>) != null && ((Dictionary<string, object>)o).TryGetValue(key, out var v)
                ? v as Dictionary<string, object> : null;
        }

        public static string Str(Dictionary<string, object> o, string key, string fallback = null)
        {
            return o != null && o.TryGetValue(key, out var v) && v is string s ? s : fallback;
        }

        public static List<object> List(Dictionary<string, object> o, string key)
        {
            return o != null && o.TryGetValue(key, out var v) ? v as List<object> : null;
        }

        static void Skip(string t, ref int i)
        {
            while (i < t.Length && char.IsWhiteSpace(t[i])) i++;
        }

        static object Value(string t, ref int i)
        {
            Skip(t, ref i);
            if (i >= t.Length) throw new FormatException("unexpected end");
            char c = t[i];
            if (c == '{') return Object(t, ref i);
            if (c == '[') return Array(t, ref i);
            if (c == '"') return String(t, ref i);
            if (t.Length - i >= 4 && string.CompareOrdinal(t, i, "true", 0, 4) == 0) { i += 4; return true; }
            if (t.Length - i >= 5 && string.CompareOrdinal(t, i, "false", 0, 5) == 0) { i += 5; return false; }
            if (t.Length - i >= 4 && string.CompareOrdinal(t, i, "null", 0, 4) == 0) { i += 4; return null; }
            int start = i;
            while (i < t.Length && "+-0123456789.eE".IndexOf(t[i]) >= 0) i++;
            if (start == i) throw new FormatException("bad value at " + i);
            return double.Parse(t.Substring(start, i - start), CultureInfo.InvariantCulture);
        }

        static Dictionary<string, object> Object(string t, ref int i)
        {
            var o = new Dictionary<string, object>();
            i++;
            Skip(t, ref i);
            if (t[i] == '}') { i++; return o; }
            while (true)
            {
                Skip(t, ref i);
                string key = String(t, ref i);
                Skip(t, ref i);
                if (t[i] != ':') throw new FormatException("expected : at " + i);
                i++;
                o[key] = Value(t, ref i);
                Skip(t, ref i);
                if (t[i] == ',') { i++; continue; }
                if (t[i] == '}') { i++; return o; }
                throw new FormatException("expected , or } at " + i);
            }
        }

        static List<object> Array(string t, ref int i)
        {
            var a = new List<object>();
            i++;
            Skip(t, ref i);
            if (t[i] == ']') { i++; return a; }
            while (true)
            {
                a.Add(Value(t, ref i));
                Skip(t, ref i);
                if (t[i] == ',') { i++; continue; }
                if (t[i] == ']') { i++; return a; }
                throw new FormatException("expected , or ] at " + i);
            }
        }

        static string String(string t, ref int i)
        {
            if (t[i] != '"') throw new FormatException("expected string at " + i);
            i++;
            var sb = new StringBuilder();
            while (true)
            {
                char c = t[i++];
                if (c == '"') return sb.ToString();
                if (c != '\\') { sb.Append(c); continue; }
                char e = t[i++];
                switch (e)
                {
                    case '"': sb.Append('"'); break;
                    case '\\': sb.Append('\\'); break;
                    case '/': sb.Append('/'); break;
                    case 'b': sb.Append('\b'); break;
                    case 'f': sb.Append('\f'); break;
                    case 'n': sb.Append('\n'); break;
                    case 'r': sb.Append('\r'); break;
                    case 't': sb.Append('\t'); break;
                    case 'u': sb.Append((char)Convert.ToInt32(t.Substring(i, 4), 16)); i += 4; break;
                    default: throw new FormatException("bad escape at " + i);
                }
            }
        }

        /// <summary>A JSON string literal, for hosts building bridge requests by hand.</summary>
        public static string Quote(string s)
        {
            var sb = new StringBuilder("\"");
            foreach (char c in s)
            {
                if (c == '"') sb.Append("\\\"");
                else if (c == '\\') sb.Append("\\\\");
                else if (c < 0x20) sb.Append("\\u").Append(((int)c).ToString("x4"));
                else sb.Append(c);
            }
            return sb.Append('"').ToString();
        }
    }
}
