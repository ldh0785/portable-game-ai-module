using UnityEngine;

/// A figure made of simple shapes. It only knows how to look, walk and speak. What to do is decided elsewhere.
public class Person : MonoBehaviour
{
    public string title = "", doing = "", speech = "";
    public bool working;   // swings the arms
    readonly Transform[] limbs = new Transform[4];   // arm, leg, arm, leg
    float speechUntil;
    bool walking;

    public static Person Create(string title, Color shirt, Color hair, Vector3 at)
    {
        var person = new GameObject(title).AddComponent<Person>();
        person.title = title;
        var body = person.transform;
        Part(PrimitiveType.Cube, new Vector3(0.5f, 0.6f, 0.28f), new Vector3(0, 0.95f, 0), shirt, body);
        Part(PrimitiveType.Sphere, Vector3.one * 0.46f, new Vector3(0, 1.48f, 0), new Color(0.94f, 0.78f, 0.63f), body);
        Part(PrimitiveType.Sphere, new Vector3(0.5f, 0.34f, 0.5f), new Vector3(0, 1.62f, -0.04f), hair, body);
        for (int side = 0; side < 2; side++)
        {
            float x = side * 2 - 1;
            Part(PrimitiveType.Sphere, new Vector3(0.06f, 0.08f, 0.04f), new Vector3(0.09f * x, 1.47f, 0.22f), Color.black, body);
            person.limbs[side * 2] = Limb(new Vector3(0.33f * x, 1.22f, 0), 0.55f, 0.13f, shirt * 0.8f, body);
            person.limbs[side * 2 + 1] = Limb(new Vector3(0.13f * x, 0.66f, 0), 0.66f, 0.17f, new Color(0.29f, 0.26f, 0.22f), body);
        }
        body.position = at;
        body.rotation = Quaternion.Euler(0, 180, 0);
        return person;
    }

    public static GameObject Part(PrimitiveType shape, Vector3 size, Vector3 at, Color color, Transform parent)
    {
        var part = GameObject.CreatePrimitive(shape);
        Destroy(part.GetComponent<Collider>());
        part.transform.SetParent(parent, false);
        part.transform.localPosition = at;
        part.transform.localScale = size;
        part.GetComponent<Renderer>().sharedMaterial = new Material(Resources.Load<Material>("Paint")) { color = color };
        return part;
    }

    static Transform Limb(Vector3 at, float length, float width, Color color, Transform parent)
    {
        var joint = new GameObject("limb").transform;
        joint.SetParent(parent, false);
        joint.localPosition = at;
        Part(PrimitiveType.Cube, new Vector3(width, length, width), new Vector3(0, -length / 2, 0), color, joint);
        return joint;
    }

    public void Say(string line)
    {
        speech = line;
        speechUntil = Time.time + 3 + line.Length * 0.06f;
    }

    public float Distance(Vector3 other)
    {
        other.y = transform.position.y;
        return Vector3.Distance(transform.position, other);
    }

    public void Face(Vector3 target)
    {
        var way = target - transform.position;
        way.y = 0;
        if (way.magnitude > 0.05f)
            transform.rotation = Quaternion.Slerp(transform.rotation, Quaternion.LookRotation(way), 12 * Time.deltaTime);
    }

    /// Walks toward a point. Call it every frame. Returns true on arrival.
    public bool WalkTo(Vector3 target, float speed, float reach = 0.3f)
    {
        target.y = transform.position.y;
        walking = Distance(target) > reach;
        if (!walking) return true;
        Face(target);
        transform.position = Vector3.MoveTowards(transform.position, target, speed * Time.deltaTime);
        return false;
    }

    public void Stop() => walking = false;

    void LateUpdate()
    {
        if (Time.time > speechUntil) speech = "";
        float swing = walking ? Mathf.Sin(Time.time * 10) * 35 : 0;
        for (int i = 0; i < 4; i++) limbs[i].localRotation = Quaternion.Euler(i == 0 || i == 3 ? swing : -swing, 0, 0);
        if (working) limbs[2].localRotation = Quaternion.Euler(-110 + Mathf.Sin(Time.time * 12) * 28, 0, 0);
    }
}
