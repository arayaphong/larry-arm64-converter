half4 _Color;
float _MotionRateGlobal, _MotionRateGlobal_Pixel;
float _NoiseMotionRate, _NoiseFrequency, _NoiseScale;
float _Brightness_Min, _Brightness_Max, _ElectricitySharpness;
float _MiddleOpacityMult, _MiddleOpacityFalloff;

struct Varyings {
    float4 position : SV_POSITION;
    float2 uv : TEXCOORD0;
};

float flicker(float time) {
    return frac(3.0 * time) * frac(1.123 * time);
}

Varyings vert(appdata_full input) {
    Varyings output;
    float2 uv = input.texcoord.xy;
    float t = frac(_Time.y * 0.05) * 25.0 * _MotionRateGlobal;
    float jump = t + 8.93 * (floor(3.0 * t) + floor(1.123 * t));
    float strength = lerp(0.5, 1.0, flicker(t));
    float4 amplitudes = float4(5.0, 0.5, 0.25, 1.5) * _NoiseScale;
    float4 zPhase = uv.y + jump * _NoiseMotionRate * float4(0.15, 0.15, 3.0, -0.1051);
    float4 yPhase = uv.y + (jump + 2.0) * _NoiseMotionRate * float4(0.256, 0.190731, 2.70593, -0.107335);
    float z = dot(amplitudes, sin(zPhase * _NoiseFrequency * float4(8.567, 93.15, 193.176, 25.31)));
    amplitudes.x *= strength;
    amplitudes.w += strength;
    float y = dot(amplitudes, sin(yPhase * _NoiseFrequency * float4(7.071, 79.533, 179.532, 23.0917)));
    // Pin both ends to their electrodes.
    input.vertex.yz += float2(y, z) * (1.0 - abs(2.0 * uv.y - 1.0));
    output.position = UnityObjectToClipPos(input.vertex);
    output.uv = uv;
    return output;
}

half4 frag(Varyings input) : SV_Target {
    float t = frac(_Time.y * 0.05) * 25.0 * _MotionRateGlobal_Pixel;
    float brightness = lerp(_Brightness_Min, _Brightness_Max, flicker(t));
    float core = 1.0 - abs(sin(3.33 * input.uv.x + 1.5));
    float edge = pow(abs(2.0 * input.uv.y - 1.0), _MiddleOpacityFalloff);
    float intensity = pow(saturate(core) * brightness, _ElectricitySharpness);
    intensity *= sin(3.11 * input.uv.y) * lerp(_MiddleOpacityMult, 1.0, edge);
    return half4(_Color.rgb * intensity, 1);
}
