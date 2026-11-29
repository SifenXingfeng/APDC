# Preserve the artwork's original brightness outside hover and press feedback.
Includes = {
    "buttonstate.fxh"
}

PixelShader = {
    Samplers = {
        MapTexture = {
            Index = 0
            MagFilter = "Linear"
            MinFilter = "Linear"
            MipFilter = "None"
            AddressU = "Clamp"
            AddressV = "Clamp"
        }
    }
}

VertexStruct VS_OUTPUT {
    float4 vPosition : PDX_POSITION;
    float2 vTexCoord : TEXCOORD0;
};

VertexShader = {
    MainCode VertexShader
    [[
        VS_OUTPUT main(const VS_INPUT v)
        {
            VS_OUTPUT Out;
            Out.vPosition = mul(WorldViewProjectionMatrix, float4(v.vPosition.xyz, 1));
            Out.vTexCoord = v.vTexCoord + Offset;
            return Out;
        }
    ]]
}

PixelShader = {
    MainCode PixelShaderUp
    [[
        float4 main(VS_OUTPUT v) : PDX_COLOR
        {
            return tex2D(MapTexture, v.vTexCoord) * Color;
        }
    ]]

    MainCode PixelShaderOver
    [[
        float4 main(VS_OUTPUT v) : PDX_COLOR
        {
            float4 OutColor = tex2D(MapTexture, v.vTexCoord) * Color;
            OutColor.rgb = saturate(OutColor.rgb + (0.5 + OutColor.rgb) * 0.12);
            return OutColor;
        }
    ]]

    MainCode PixelShaderDown
    [[
        float4 main(VS_OUTPUT v) : PDX_COLOR
        {
            float4 OutColor = tex2D(MapTexture, v.vTexCoord) * Color;
            OutColor.rgb *= 0.55;
            return OutColor;
        }
    ]]

    MainCode PixelShaderDisable
    [[
        float4 main(VS_OUTPUT v) : PDX_COLOR
        {
            return tex2D(MapTexture, v.vTexCoord) * Color;
        }
    ]]
}

BlendState BlendState {
    BlendEnable = yes
    SourceBlend = "src_alpha"
    DestBlend = "inv_src_alpha"
}

Effect Up {
    VertexShader = "VertexShader"
    PixelShader = "PixelShaderUp"
}

Effect Over {
    VertexShader = "VertexShader"
    PixelShader = "PixelShaderOver"
}

Effect Down {
    VertexShader = "VertexShader"
    PixelShader = "PixelShaderDown"
}

Effect Disable {
    VertexShader = "VertexShader"
    PixelShader = "PixelShaderDisable"
}
