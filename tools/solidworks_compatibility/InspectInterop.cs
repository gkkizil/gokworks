using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Web.Script.Serialization;

// Reflection-only: this checker never instantiates SOLIDWORKS or opens CAD.
public static class InspectInterop
{
    public static void Run(string directory, string output)
    {
        var interfaces = new Dictionary<string, object>();
        var constants = new Dictionary<string, object>();
        var assemblies = new List<object>();
        foreach (string name in new [] { "sldworks", "swconst" })
        {
            Assembly assembly = Assembly.ReflectionOnlyLoadFrom(Path.Combine(directory, "SolidWorks.Interop." + name + ".dll"));
            assemblies.Add(new { name = assembly.GetName().Name, version = assembly.GetName().Version.ToString(),
                public_key_token = BitConverter.ToString(assembly.GetName().GetPublicKeyToken()).Replace("-", "").ToLowerInvariant() });
            foreach (Type type in assembly.GetExportedTypes())
            {
                if (type.IsEnum)
                    foreach (FieldInfo field in type.GetFields(BindingFlags.Public | BindingFlags.Static))
                        constants[field.Name] = Convert.ToInt64(field.GetRawConstantValue());
                if (!type.IsInterface) continue;
                var members = new Dictionary<string, object>();
                foreach (MethodInfo method in type.GetMethods())
                {
                    if (method.IsSpecialName) continue;
                    var args = new List<string>();
                    foreach (ParameterInfo p in method.GetParameters()) args.Add(p.ParameterType.FullName);
                    members[method.Name] = new { kind = "method", returns = method.ReturnType.FullName, parameters = args };
                }
                foreach (PropertyInfo property in type.GetProperties())
                {
                    var args = new List<string>();
                    foreach (ParameterInfo p in property.GetIndexParameters()) args.Add(p.ParameterType.FullName);
                    members[property.Name] = new { kind = "property", returns = property.PropertyType.FullName,
                        read = property.CanRead, write = property.CanWrite, parameters = args };
                }
                string guid = "";
                foreach (CustomAttributeData attribute in CustomAttributeData.GetCustomAttributes(type))
                    if (attribute.Constructor.DeclaringType.FullName == typeof(GuidAttribute).FullName)
                        guid = (string)attribute.ConstructorArguments[0].Value;
                interfaces[type.Name] = new { guid = guid, members = members };
            }
        }
        var json = new JavaScriptSerializer { MaxJsonLength = Int32.MaxValue, RecursionLimit = 30 };
        File.WriteAllText(output, json.Serialize(new { assemblies = assemblies, interfaces = interfaces, constants = constants }));
    }
}
