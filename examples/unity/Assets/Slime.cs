using UnityEngine;

/// The only enemy. It hops to the guard and hits.
public class Slime : MonoBehaviour
{
    public Guard prey;
    public Village game;
    float hp = 100;
    Transform body;

    void Start()
    {
        body = Person.Part(PrimitiveType.Sphere, Vector3.one, Vector3.zero, new Color(0.36f, 0.76f, 0.34f), transform).transform;
        foreach (int side in new[] { -1, 1 })
            Person.Part(PrimitiveType.Sphere, new Vector3(0.12f, 0.2f, 0.08f), new Vector3(0.17f * side, 0.15f, 0.42f), Color.black, body);
    }

    public void Hurt(float amount)
    {
        hp -= amount;
        if (hp <= 0) game.SlimeGone();
    }

    void Update()
    {
        float hop = Mathf.Abs(Mathf.Sin(Time.time * 5));
        body.localScale = new Vector3(1.15f - hop * 0.2f, 0.7f + hop * 0.3f, 1.15f - hop * 0.2f);
        body.localPosition = new Vector3(0, 0.38f + hop * 0.25f, 0);
        var way = prey.body.transform.position - transform.position;
        way.y = 0;
        transform.rotation = Quaternion.LookRotation(way);
        if (way.magnitude > 1.3f) transform.position += way.normalized * 2 * Time.deltaTime;
        else prey.Hit(13 * Time.deltaTime);
    }
}
