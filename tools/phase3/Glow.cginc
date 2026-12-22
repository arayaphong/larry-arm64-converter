half4 _Color;
float _ElectricityBrightness;

struct Varyings {
    float4 position : SV_POSITION;
    float3 view : TEXCOORD0;
};

Varyings vert(appdata_full input) {
    Varyings output;
    output.position = UnityObjectToClipPos(input.vertex);
    float3 normal = normalize(input.normal);
    float3 tangent = normalize(input.tangent.xyz);
    float3 bitangent = cross(normal, tangent) * input.tangent.w;
    output.view = mul(float3x3(tangent, bitangent, normal), ObjSpaceViewDir(input.vertex));
    return output;
}

half4 frag(Varyings input) : SV_Target {
    float facing = saturate(normalize(input.view).z);
    float glow = 1.0 - pow(1.0 - facing, 0.7);
    float pulse = 0.8 + 0.2 * sin(1000.0 * _Time.x);
    return half4(_Color.rgb * (_ElectricityBrightness * pulse * glow * glow * glow), 1);
}
