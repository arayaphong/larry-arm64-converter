// Both GLES variants add two samples, including the one named "Texture x Texture".
sampler2D _MainTex, _AdditiveTex;
float4 _MainTex_ST, _AdditiveTex_ST;
float4 _ScrollingSpeedBase, _ScrollingSpeedAdditive;
#ifdef SCROLL_TINT
half4 _Color;
#endif

struct Varyings {
    float4 position : SV_POSITION;
    float4 uv : TEXCOORD0;
    half4 tint : COLOR;
};

Varyings vert(appdata_full input) {
    Varyings output;
    output.position = UnityObjectToClipPos(input.vertex);
    float2 baseUV = input.texcoord.xy + frac(_Time.y * _ScrollingSpeedBase.xy);
    float2 detailUV = input.texcoord.xy + frac(_Time.y * _ScrollingSpeedAdditive.xy);
    output.uv.xy = TRANSFORM_TEX(baseUV, _MainTex);
    output.uv.zw = TRANSFORM_TEX(detailUV, _AdditiveTex);
    output.tint = input.color;
    #ifdef SCROLL_TINT
    output.tint *= _Color;
    #endif
    return output;
}

half4 frag(Varyings input) : SV_Target {
    return input.tint * (tex2D(_MainTex, input.uv.xy) + tex2D(_AdditiveTex, input.uv.zw));
}
