Includes = {
	"constants.fxh"
	"standardfuncsgfx.fxh"
	"shadow.fxh"
	"tiled_pointlights.fxh"
	"fow.fxh"
}

PixelShader =
{
	Samplers =
	{
		DiffuseMap =
		{
			Index = 0
			#MipMapLodBias = -1.0
			MagFilter = "Linear"
			MinFilter = "Linear"
			MipFilter = "Linear"
			AddressU = "Wrap"
			AddressV = "Wrap"
		}
		SpecularMap =
		{
			Index = 1
			MagFilter = "Linear"
			MinFilter = "Linear"
			MipFilter = "Linear"
			AddressU = "Wrap"
			AddressV = "Wrap"
		}
		NormalMap =
		{
			Index = 2
			MagFilter = "Linear"
			MinFilter = "Linear"
			MipFilter = "Linear"
			AddressU = "Wrap"
			AddressV = "Wrap"
		}
		FlagMap =
		{
			Index = 3
			MagFilter = "Linear"
			MinFilter = "Linear"
			MipFilter = "None"
			AddressU = "Wrap"
			AddressV = "Wrap"
		}
		SnowMudData =
		{
			Index = 4
			MagFilter = "Linear"
			MinFilter = "Linear"
			MipFilter = "Linear"
			AddressU = "Wrap"
			AddressV = "Wrap"
		}
		IntelMap =
		{
			Index = 5
			MagFilter = "Linear"
			MinFilter = "Linear"
			MipFilter = "Linear"
			AddressU = "Clamp"
			AddressV = "Clamp"
		}
		FOWNoise =
		{
			Index = 6
			MagFilter = "Linear"
			MinFilter = "Linear"
			MipFilter = "Linear"
			AddressU = "Wrap"
			AddressV = "Wrap"
		}
		EnvironmentMap =
		{
			Index = 7
			MagFilter = "Linear"
			MinFilter = "Linear"
			MipFilter = "Linear"
			AddressU = "Clamp"
			AddressV = "Clamp"
			Type = "Cube"
		}
		LightIndexMap =
		{
			Index = 8
			MagFilter = "Point"
			MinFilter = "Point"
			MipFilter = "Point"
			AddressU = "Clamp"
			AddressV = "Clamp"
		}
		LightDataMap =
		{
			Index = 9
			MagFilter = "Point"
			MinFilter = "Point"
			MipFilter = "Point"
			AddressU = "Clamp"
			AddressV = "Clamp"
		}
		GradientBorderChannel1 =
		{
			Index = 10
			MagFilter = "Linear"
			MinFilter = "Linear"
			MipFilter = "Linear"
			AddressU = "Clamp"
			AddressV = "Clamp"
		}
		GradientBorderChannel2 =
		{
			Index = 11
			MagFilter = "Linear"
			MinFilter = "Linear"
			MipFilter = "Linear"
			AddressU = "Clamp"
			AddressV = "Clamp"
		}	
		ProvinceSecondaryColorMap =
		{
			Index = 12
			MagFilter = "Linear"
			MinFilter = "Linear"
			MipFilter = "Linear"
			AddressU = "Wrap"
			AddressV = "Wrap"
		}
		FOWHeight =
		{
			Index = 13
			MagFilter = "Linear"
			MinFilter = "Linear"
			MipFilter = "Linear"
			AddressU = "Wrap"
			AddressV = "Wrap"
		}
	}
}


VertexStruct VS_INPUT_PDXMESHSTANDARD
{
    float3 vPosition		: POSITION;
	float3 vNormal      	: TEXCOORD0;
	float4 vTangent			: TEXCOORD1;
	float2 vUV0				: TEXCOORD2;
@ifdef PDX_MESH_UV1
	float2 vUV1				: TEXCOORD3;
@endif
};

VertexStruct VS_INPUT_PDXMESHSTANDARD_SKINNED
{
    float3 vPosition		: POSITION;
	float3 vNormal      	: TEXCOORD0;
	float4 vTangent			: TEXCOORD1;
	float2 vUV0				: TEXCOORD2;
@ifdef PDX_MESH_UV1
	float2 vUV1				: TEXCOORD3;
@endif
	uint4 vBoneIndex 		: TEXCOORD4;
	float3 vBoneWeight		: TEXCOORD5;
};

VertexStruct VS_OUTPUT_PDXMESHSTANDARD
{
    float4 vPosition	: PDX_POSITION;
	float3 vNormal		: TEXCOORD0;
	float3 vTangent		: TEXCOORD1;
	float3 vBitangent	: TEXCOORD2;
	float2 vUV0			: TEXCOORD3;
	float2 vUV1			: TEXCOORD4;
	float4 vPos_Height	: TEXCOORD5;
};

VertexStruct VS_OUTPUT_PDXMESHSHADOW
{
    float4 vPosition	: PDX_POSITION;
	float4 vDepthUV0	: TEXCOORD0;
};

VertexStruct VS_INPUT_DEBUGNORMAL
{
    float3 vPosition		: POSITION;
	float3 vNormal      	: TEXCOORD0;
	float4 vTangent			: TEXCOORD1;
	float2 vUV0				: TEXCOORD2;
	float2 vUV1				: TEXCOORD3;
	float  vOffset      	: TEXCOORD6;
};

VertexStruct VS_INPUT_DEBUGNORMAL_SKINNED
{
    float3 vPosition		: POSITION;
	float3 vNormal      	: TEXCOORD0;
	float4 vTangent			: TEXCOORD1;
	float2 vUV0				: TEXCOORD2;
	float2 vUV1				: TEXCOORD3;
	uint4 vBoneIndex		: TEXCOORD4;
	float3 vBoneWeight		: TEXCOORD5;
	float  vOffset      	: TEXCOORD6;
};

VertexStruct VS_OUTPUT_DEBUGNORMAL
{
    float4 vPosition : PDX_POSITION;
	float2 vUV0		 : TEXCOORD0;
	float  vOffset	 : TEXCOORD1;
};


ConstantBuffer( 1, 28 )
{
	float4x4 WorldMatrix;

	#// CMeshUserData
	float4 AtlasCoordinate;
	float vUVAnimSpeed;
};

#// this const buffer is only valid for trains
ConstantBuffer( 1, 28 )
{
	float4x4 WorldMatrix2; // an alias of WorldMatrix. i have to put a matrix here to shift train user data by 4x4 matrix since WorldMatrix is actually valud and being used
	float4 TrainColor;
	float2 TrainAlphaStart;
	float2 TrainAlphaDir;
};

ConstantBuffer( 2, 41 )
{
	float4x4 matBones[50]; // : Bones :register( c41 ); // 50 * 4 registers 41 - 241 
};


Code
[[

static const int PDXMESH_MAX_INFLUENCE = 4;

]]


VertexShader =
{
	MainCode VertexPdxMeshStandard
	[[
		
		VS_OUTPUT_PDXMESHSTANDARD main( const VS_INPUT_PDXMESHSTANDARD v )
		{
		  	VS_OUTPUT_PDXMESHSTANDARD Out;
					
			float4 vPosition = float4( v.vPosition.xyz, 1.0f );
			Out.vNormal = normalize( mul( CastTo3x3( WorldMatrix ), v.vNormal ) );
			Out.vTangent = normalize( mul( CastTo3x3( WorldMatrix ), v.vTangent.xyz ) );
			Out.vBitangent = normalize( cross( Out.vNormal, Out.vTangent ) * v.vTangent.w );
		
			Out.vPosition = mul( WorldMatrix, vPosition );
			Out.vPos_Height.xyz = Out.vPosition.xyz;
			Out.vPos_Height.w = v.vPosition.y;
			Out.vPos_Height /= WorldMatrix[3][3];
			Out.vPosition = mul( ViewProjectionMatrix, Out.vPosition );
			
			Out.vUV0 = v.vUV0;
#ifdef PDX_MESH_UV1
			Out.vUV1 = v.vUV1;
#else
			Out.vUV1 = v.vUV0;
#endif
		
			return Out;
		}
	]]

	MainCode VertexPdxMeshStandardSkinned
	[[
		
		VS_OUTPUT_PDXMESHSTANDARD main( const VS_INPUT_PDXMESHSTANDARD_SKINNED v )
		{
		  	VS_OUTPUT_PDXMESHSTANDARD Out;
					
			float4 vPosition = float4( v.vPosition.xyz, 1.0 );
			float4 vSkinnedPosition = float4( 0, 0, 0, 0 );
			float3 vSkinnedNormal = float3( 0, 0, 0 );
			float3 vSkinnedTangent = float3( 0, 0, 0 );
			float3 vSkinnedBitangent = float3( 0, 0, 0 );
		
			float4 vWeight = float4( v.vBoneWeight.xyz, 1.0f - v.vBoneWeight.x - v.vBoneWeight.y - v.vBoneWeight.z );
		
			for( int i = 0; i < PDXMESH_MAX_INFLUENCE; ++i )
		    {
				int nIndex = int( v.vBoneIndex[i] );
				float4x4 mat = matBones[nIndex];
				vSkinnedPosition += mul( mat, vPosition ) * vWeight[i];
		
				float3 vNormal = mul( CastTo3x3(mat), v.vNormal );
				float3 vTangent = mul( CastTo3x3(mat), v.vTangent.xyz );
				float3 vBitangent = cross( vNormal, vTangent ) * v.vTangent.w;
		
				vSkinnedNormal += vNormal * vWeight[i];
				vSkinnedTangent += vTangent * vWeight[i];
				vSkinnedBitangent += vBitangent * vWeight[i];
			}
		
			Out.vPosition = mul( WorldMatrix, vSkinnedPosition );
			Out.vPos_Height.xyz = Out.vPosition.xyz;
			Out.vPos_Height.w = vSkinnedPosition.y;
			Out.vPos_Height /= WorldMatrix[3][3];
			Out.vPosition = mul( ViewProjectionMatrix, Out.vPosition );
		
			Out.vNormal = normalize( mul( CastTo3x3(WorldMatrix), normalize( vSkinnedNormal ) ) );
			Out.vTangent = normalize( mul( CastTo3x3(WorldMatrix), normalize( vSkinnedTangent ) ) );
			Out.vBitangent = normalize( mul( CastTo3x3(WorldMatrix), normalize( vSkinnedBitangent ) ) );
		
			Out.vUV0 = v.vUV0;
#ifdef PDX_MESH_UV1
			Out.vUV1 = v.vUV1;
#else
			Out.vUV1 = v.vUV0;
#endif			
			return Out;
		}
	]]

	MainCode VertexPdxMeshStandardShadow
	[[
		
		VS_OUTPUT_PDXMESHSHADOW main( const VS_INPUT_PDXMESHSTANDARD v )
		{
		  	VS_OUTPUT_PDXMESHSHADOW Out;
			float4 vPosition = float4( v.vPosition.xyz, 1.0 );
			Out.vPosition = mul( WorldMatrix, vPosition );
			Out.vPosition = mul( ViewProjectionMatrix, Out.vPosition );
			Out.vDepthUV0 = float4( Out.vPosition.zw, v.vUV0 );
			return Out;
		}
	]]

	MainCode VertexPdxMeshStandardSkinnedShadow
	[[
	
		VS_OUTPUT_PDXMESHSHADOW main( const VS_INPUT_PDXMESHSTANDARD_SKINNED v )
		{
		  	VS_OUTPUT_PDXMESHSHADOW Out;
					
			float4 vPosition = float4( v.vPosition.xyz, 1.0 );
			float4 vSkinnedPosition = float4( 0, 0, 0, 0 );
		
			float4 vWeight = float4( v.vBoneWeight.xyz, 1.0f - v.vBoneWeight.x - v.vBoneWeight.y - v.vBoneWeight.z );
		
			for( int i = 0; i < PDXMESH_MAX_INFLUENCE; ++i )
		    {
				int nIndex = int( v.vBoneIndex[i] );
				float4x4 mat = matBones[nIndex];
				vSkinnedPosition += mul( mat, vPosition ) * vWeight[i];
			}
		
			Out.vPosition = mul( WorldMatrix, vSkinnedPosition );
			Out.vPosition = mul( ViewProjectionMatrix, Out.vPosition );
			Out.vDepthUV0 = float4( Out.vPosition.zw, v.vUV0 );
			return Out;
		}
	]]

	MainCode VertexDebugNormal
	[[
		
		VS_OUTPUT_DEBUGNORMAL main( const VS_INPUT_DEBUGNORMAL v )
		{
		  	VS_OUTPUT_DEBUGNORMAL Out;
		
			Out.vPosition = mul( WorldMatrix, float4( v.vPosition.xyz, 1.0 ) );
			Out.vPosition.xyz += mul( CastTo3x3(WorldMatrix), v.vNormal ) * v.vOffset * 0.3f;
			Out.vPosition = mul( ViewProjectionMatrix, Out.vPosition );	
		
			Out.vUV0 = v.vUV0;
			Out.vOffset = v.vOffset; 
		
			return Out;
		}
	]]

	MainCode VertexDebugNormalSkinned
	[[
		
		VS_OUTPUT_DEBUGNORMAL main( const VS_INPUT_DEBUGNORMAL_SKINNED v )
		{
		  	VS_OUTPUT_DEBUGNORMAL Out;
					
			float4 vPosition = float4( v.vPosition.xyz, 1.0 );
			float4 vSkinnedPosition = float4( 0, 0, 0, 0 );
			float3 vSkinnedNormal = float3( 0, 0, 0 );
		
			float4 vWeight = float4( v.vBoneWeight.xyz, 1.0f - v.vBoneWeight.x - v.vBoneWeight.y - v.vBoneWeight.z );
		
			for( int i = 0; i < PDXMESH_MAX_INFLUENCE; ++i )
		    {
				int nIndex = int( v.vBoneIndex[i] );
				float4x4 mat = matBones[nIndex];
				vSkinnedPosition += mul( mat, vPosition ) * vWeight[i];	
				vSkinnedNormal += mul( CastTo3x3(mat), v.vNormal ) * vWeight[i];
			}
		
			Out.vPosition = mul( WorldMatrix, vSkinnedPosition );
			vSkinnedNormal = normalize( mul( CastTo3x3(WorldMatrix), vSkinnedNormal ) );
			Out.vPosition.xyz += vSkinnedNormal * v.vOffset * 0.3f * WorldMatrix[ 3 ][ 3 ];
			Out.vPosition = mul( ViewProjectionMatrix, Out.vPosition );	
		
			Out.vUV0 = v.vUV0;
			Out.vOffset = v.vOffset; 
			return Out;
		}
	]]
}

PixelShader =
{

	MainCode PixelPdxMeshStandard
	[[
		float3 ApplySnowMesh( float3 vColor, float3 vPos, inout float3 vNormal, float4 vFoWColor, out float vSnowAlpha )
		{
			float vIsSnow = GetSnow( vFoWColor );
			float vSnowFade = saturate( saturate( vNormal.y - saturate( 1.0f - vIsSnow ) )*vIsSnow*5.5f*saturate( ( vNormal.y - 0.5f ) * 1000.0f ) );
						
			float vOpacity = cam_distance( SNOW_CAM_MIN, SNOW_CAM_MAX );
			vOpacity = SNOW_OPACITY_MIN + vOpacity * ( SNOW_OPACITY_MAX - SNOW_OPACITY_MIN );
			
			vColor = lerp( vColor, SNOW_COLOR, vSnowFade * vOpacity );
			vSnowAlpha = saturate( vIsSnow * 1.5f ) * vOpacity;
			
			//vNormal.y += 0.5f * vSnowFade;
			//vNormal = normalize( vNormal );
			
			return vColor;
		}

		float4 main( VS_OUTPUT_PDXMESHSTANDARD In ) : PDX_COLOR
		{
			float2 vUV0 = In.vUV0;

		#ifdef UV_ANIM
			const float SPEED_SCALE = 2.0f;
			float t = frac(vGlobalTime * vUVAnimSpeed * SPEED_SCALE);
			vUV0.y += t;
		#endif
		
		#ifdef ATLAS
			float4 vDiffuse = tex2D( DiffuseMap, (vUV0 + AtlasCoordinate.xy) / AtlasCoordinate.zw );
		#else
			float4 vDiffuse = tex2D( DiffuseMap, vUV0 );
		#endif	

		#ifdef ALPHA_TEST
			clip(vDiffuse.a - 1.0);
		#endif
		
			float3 vPos = In.vPos_Height.xyz;
		
			float3 vColor = vDiffuse.rgb;
			float3 vInNormal = normalize( In.vNormal );
			float4 vProperties = tex2D( SpecularMap, vUV0 );
			
			LightingProperties lightingProperties;
			
		#ifdef PDX_IMPROVED_BLINN_PHONG
			float4 vNormalMap = tex2D( NormalMap, vUV0 );
			
			#ifdef EMISSIVE
				float vEmissive = vNormalMap.b;
			#endif
			float3 vNormalSample =  UnpackRRxGNormal(vNormalMap);
			
			lightingProperties._Glossiness = vProperties.a;
		#else
			#ifdef EMISSIVE
				float vEmissive = vProperties.b;
			#endif
			float3 vNormalSample = UnpackNormal( NormalMap, vUV0 );
			
			lightingProperties._SpecularColor = vec3(vProperties.a);
			#ifdef GLOSSINESS
				lightingProperties._Glossiness = vProperties.g * 2048.0 * vProperties.g + 0.00001; // Small epsilon to avoid 0^0
			#else
				lightingProperties._Glossiness = SPECULAR_WIDTH;
			#endif
		#endif
		
			lightingProperties._NonLinearGlossiness = GetNonLinearGlossiness(lightingProperties._Glossiness);
		
			float3x3 TBN = Create3x3( normalize( In.vTangent ), normalize( In.vBitangent ), vInNormal );
			float3 vNormal = normalize(mul( vNormalSample, TBN ));
			
			// self shadowing
			float fShadowTerm = 1.0f;//CalculateShadowCascaded(vPos, ShadowMap);
			//fShadowTerm = (1.0f - SHADOW_WEIGHT_MESH) + SHADOW_WEIGHT_MESH * fShadowTerm;

			float vSnowAlpha = 0;
		#ifdef PDX_SNOW
			float4 vFoWColor = GetMudSnowColor( vPos, SnowMudData );
			vColor = ApplySnowMesh( vColor, vPos, vNormal, vFoWColor, vSnowAlpha );	
		#endif

		#ifdef PDX_GRADIENT_BORDERS
			// Gradient Borders
			float2 map_uv = float2( ( ( vPos.x+0.5f ) / MAP_SIZE_X ), ( ( vPos.z+0.5f-MAP_SIZE_Y ) / -MAP_SIZE_Y ));
			
			float vBloomAlpha = 0.0f;
			gradient_border_apply( vColor.rgb, vNormal, map_uv, GradientBorderChannel1, GradientBorderChannel2, 1.0f, vGBCamDistOverride_GBOutlineCutoff.zw, vGBCamDistOverride_GBOutlineCutoff.xy, vBloomAlpha );

			// Secondary color mask
			secondary_color_mask( vColor.rgb, vNormal, map_uv, ProvinceSecondaryColorMap, vBloomAlpha );	
		#endif
		
			lightingProperties._WorldSpacePos = vPos;
			lightingProperties._ToCameraDir = normalize(vCamPos - vPos);
			lightingProperties._Normal = vNormal;

		#ifdef PDX_IMPROVED_BLINN_PHONG
			float SpecRemapped = vProperties.g * vProperties.g * 0.4;
			float MetalnessRemapped = 1.0 - (1.0 - vProperties.b) * (1.0 - vProperties.b);
			lightingProperties._Diffuse = MetalnessToDiffuse(MetalnessRemapped, vColor);
			lightingProperties._SpecularColor = MetalnessToSpec(MetalnessRemapped, vColor, SpecRemapped);
		#else
			lightingProperties._Diffuse = vColor;
		#endif
			
			float3 diffuseLight = vec3(0.0);
			float3 specularLight = vec3(0.0);
			CalculateSunLight(lightingProperties, fShadowTerm, diffuseLight, specularLight);
			CalculatePointLights(lightingProperties, LightDataMap, LightIndexMap, diffuseLight, specularLight);
		
		#ifdef PDX_IMPROVED_BLINN_PHONG
			float3 vEyeDir = normalize( vPos - vCamPos.xyz );
			float3 reflection = reflect( vEyeDir, vNormal );
			float MipmapIndex = GetEnvmapMipLevel(lightingProperties._Glossiness); 
			
			float3 reflectiveColor = texCUBElod( EnvironmentMap, float4(reflection, MipmapIndex) ).rgb * CubemapIntensity;
			specularLight += reflectiveColor * FresnelGlossy(lightingProperties._SpecularColor, -vEyeDir, lightingProperties._Normal, lightingProperties._Glossiness);
		#endif
		
		#ifdef PDX_SNOW
			vColor = ComposeLightSnow(lightingProperties, diffuseLight, specularLight, vSnowAlpha);
		#else
			vColor = ComposeLightMesh(lightingProperties, diffuseLight, specularLight, vSnowAlpha);
		#endif

			float3 vGlobalNormal = CalcGlobeNormal( vPos.xz );

			float alpha = 0.0f;
		#ifdef EMISSIVE
			float vDayNightFactor = DayNightFactor( vGlobalNormal );
			vEmissive = vEmissive * vDayNightFactor;
			//vColor = lerp( vColor, float3(1,0.7,0), vEmissive * vDayNightFactor );	
			vColor = lerp( vColor, vDiffuse.rgb, vEmissive );
			alpha = vEmissive;
		#endif
		
			float FogColorFactor = 0.0;
			float FogAlphaFactor = 0.0;
			GetFogFactors( FogColorFactor, FogAlphaFactor, vPos, 0.0 /*In.vPos_Height.w * 1.0 + 2.5*/, FOWNoise, FOWHeight, IntelMap);
			vColor = ApplyFOW( vColor, FogColorFactor, min( FogAlphaFactor, NegFogMultiplier ) );

			vColor.rgb = ApplyDistanceFog( vColor.rgb, vPos );			
			vColor.rgb = DayNight( vColor.rgb, vGlobalNormal );

/*		#ifdef RIM_LIGHT
			float vRim = smoothstep( RIM_START, RIM_END, 1.0f - dot( vInNormal, lightingProperties._ToCameraDir ) );
			vColor.rgb = lerp( vColor.rgb, RIM_COLOR.rgb, vRim );
		#endif	
*/			

			DebugReturn(vColor, lightingProperties, fShadowTerm);
			
		#ifdef TRAIN
			alpha = TrainColor.a;
			vColor *= TrainColor.rgb;
			float2 toPos = vPos.xz - TrainAlphaStart;
			float cosPos2d = dot( normalize( toPos ), TrainAlphaDir );
			float clipalpha = step( 0.0f, cosPos2d );
			float smoothalpha = smoothstep( 0.0f, 2.5f, length( toPos ) );

			alpha *= clipalpha * smoothalpha;

			return float4(vColor, alpha);
		#else
			return float4(vColor, max(alpha, MinMeshAlpha));
		#endif
		}
	]]
	
	MainCode PixelPdxMeshBorder
	[[
	
		float4 main( VS_OUTPUT_PDXMESHSTANDARD In ) : PDX_COLOR
		{
			float4 vDiffuse = tex2D( DiffuseMap, In.vUV0 );
			
		#ifdef ALPHA_TEST
			clip(vDiffuse.a - 1.0);
		#endif
			
			float3 vPos = In.vPos_Height.xyz;
		
			float3 vColor = vDiffuse.rgb;
			float4 vProperties = tex2D( SpecularMap, In.vUV0 );
			
			float4 vNormalMap = tex2D( NormalMap, In.vUV0 );
			float3 vNormalSample = UnpackRRxGNormal(vNormalMap);
			
			LightingProperties lightingProperties;
			lightingProperties._Glossiness = vProperties.a;
			lightingProperties._NonLinearGlossiness = GetNonLinearGlossiness(lightingProperties._Glossiness);
		
			float3 vInNormal = normalize( In.vNormal );
			float3x3 TBN = Create3x3( normalize( In.vTangent ), normalize( In.vBitangent ), vInNormal );
			float3 vNormal = normalize( mul( vNormalSample, TBN ) );

			lightingProperties._WorldSpacePos = vPos;
			lightingProperties._ToCameraDir = normalize(vCamPos - vPos);
			lightingProperties._Normal = vNormal;

			float SpecRemapped = vProperties.g * vProperties.g * 0.4;
			float MetalnessRemapped = 1.0 - (1.0 - vProperties.b) * (1.0 - vProperties.b);
			lightingProperties._Diffuse = MetalnessToDiffuse(MetalnessRemapped, vColor);
			lightingProperties._SpecularColor = MetalnessToSpec(MetalnessRemapped, vColor, SpecRemapped);
			
			float3 diffuseLight = vec3(0.0);
			float3 specularLight = vec3(0.0);
			ImprovedBlinnPhong(BORDER_SUN_INTENSITY, normalize(BORDER_SUN_DIRECTION), lightingProperties, diffuseLight, specularLight);
		
			//float3 vEyeDir = normalize( vPos - vCamPos.xyz );
			//float3 reflection = reflect( vEyeDir, vNormal );
			//float MipmapIndex = GetEnvmapMipLevel(lightingProperties._Glossiness); 
			
			//float3 reflectiveColor = texCUBElod( EnvironmentMap, float4(reflection, MipmapIndex) ).rgb * CubemapIntensity;
			//specularLight += reflectiveColor * FresnelGlossy(lightingProperties._SpecularColor, -vEyeDir, lightingProperties._Normal, lightingProperties._Glossiness);
		
			float3 DayAmbientColors[6];
			DayAmbientColors[0] = AmbientPosX;
			DayAmbientColors[1] = AmbientNegX;
			DayAmbientColors[2] = AmbientPosY;
			DayAmbientColors[3] = AmbientNegY;
			DayAmbientColors[4] = AmbientPosZ;
			DayAmbientColors[5] = AmbientNegZ;
		
			float3 vAmbientColor = AmbientLight(lightingProperties._Normal, 0.0, DayAmbientColors, DayAmbientColors);
			float3 diffuse = ((vAmbientColor + diffuseLight) * lightingProperties._Diffuse) * HdrRange;
			vColor = diffuse + specularLight;

			//vColor.rgb = ApplyDistanceFog( vColor.rgb, vPos );			
			
			return float4( vColor, 0 );
		}
	]]

	MainCode PixelPdxMeshStandardShadow
	[[
			
		float4 main( VS_OUTPUT_PDXMESHSHADOW In ) : PDX_COLOR
		{
			return float4( In.vDepthUV0.xxx / In.vDepthUV0.y, 1.0f );
		}
	]]

	MainCode PixelPdxMeshNoShadow
	[[
			
		float4 main( VS_OUTPUT_PDXMESHSHADOW In ) : PDX_COLOR
		{
			clip( -1.f );
			return float4( 1,1,1,1 );
		}
	]]

	MainCode PixelPdxMeshAlphaBlendShadow
	[[
			
		float4 main( VS_OUTPUT_PDXMESHSHADOW In ) : PDX_COLOR
		{
			float4 vColor = tex2D( DiffuseMap, In.vDepthUV0.zw );
			clip( vColor.a - 0.5f );
			return float4( In.vDepthUV0.xxx / In.vDepthUV0.y, 1.0f );
		}
	]]

	MainCode PixelDebugNormal
	[[
			
		float4 main( VS_OUTPUT_DEBUGNORMAL In ) : PDX_COLOR
		{
			float4 vColor = float4( 1.0f - In.vOffset, In.vOffset, 0.0f,  1.0f );
			return vColor;
		}
	]]
}


BlendState BlendState
{
	BlendEnable = no
	AlphaTest = no
}

BlendState BlendStateAlphaTest
{
	BlendEnable = no
	AlphaTest = yes
}

BlendState BlendStateAlphaTestTrain
{
	BlendEnable = yes
	SourceBlend = "SRC_ALPHA"
	DestBlend = "INV_SRC_ALPHA"
	WriteMask = "RED|GREEN|BLUE"
}

DepthStencilState DepthStencilStateDisableTransparencyPassthrough
{
	DepthEnable = yes
	StencilEnable = yes
	FrontStencilFailOp = "stencil_op_keep"
	FrontStencilDepthFailOp = "stencil_op_keep"
	FrontStencilPassOp = "stencil_op_replace"
	FrontStencilFunc = "comparison_always"
	StencilRef = 4
	StencilWriteMask = 4
}

DepthStencilState DepthStencilStateTransparencyPassthrough
{
	DepthEnable = yes
	StencilEnable = yes
	FrontStencilFailOp = "stencil_op_keep"
	FrontStencilDepthFailOp = "stencil_op_keep"
	FrontStencilPassOp = "stencil_op_replace"
	FrontStencilFunc = "comparison_always"
	StencilRef = 8
	StencilWriteMask = 8
}

Effect PdxMeshStandard
{
	VertexShader = "VertexPdxMeshStandard"
	PixelShader = "PixelPdxMeshStandard"
	DepthStencilState = "DepthStencilStateDisableTransparencyPassthrough"
}

Effect PdxMeshStandardSkinned
{
	VertexShader = "VertexPdxMeshStandardSkinned"
	PixelShader = "PixelPdxMeshStandard"
	DepthStencilState = "DepthStencilStateDisableTransparencyPassthrough"
}

Effect PdxMeshStandardShadow
{
	VertexShader = "VertexPdxMeshStandardShadow"
	PixelShader = "PixelPdxMeshStandardShadow"
}

Effect PdxMeshStandardSkinnedShadow
{
	VertexShader = "VertexPdxMeshStandardSkinnedShadow"
	PixelShader = "PixelPdxMeshStandardShadow"
}


Effect PdxMeshStandardSnow
{
	VertexShader = "VertexPdxMeshStandard"
	PixelShader = "PixelPdxMeshStandard"
}

Effect PdxMeshStandardSnowShadow
{
	VertexShader = "VertexPdxMeshStandardShadow"
	PixelShader = "PixelPdxMeshStandardShadow"
}


Effect PdxMeshAdvanced
{
	VertexShader = "VertexPdxMeshStandard"
	PixelShader = "PixelPdxMeshStandard"
	DepthStencilState = "DepthStencilStateDisableTransparencyPassthrough"
	Defines = { "EMISSIVE" "PDX_IMPROVED_BLINN_PHONG" "RIM_LIGHT" }
}

Effect PdxMeshAdvancedSkinned
{
	VertexShader = "VertexPdxMeshStandardSkinned"
	PixelShader = "PixelPdxMeshStandard"
	DepthStencilState = "DepthStencilStateDisableTransparencyPassthrough"
	Defines = { "EMISSIVE" "PDX_IMPROVED_BLINN_PHONG" "ATLAS" "RIM_LIGHT"  }
}

Effect PdxMeshAdvancedShadow
{
	VertexShader = "VertexPdxMeshStandardShadow"
	PixelShader = "PixelPdxMeshStandardShadow"
}

Effect PdxMeshAdvancedSkinnedShadow
{
	VertexShader = "VertexPdxMeshStandardSkinnedShadow"
	PixelShader = "PixelPdxMeshStandardShadow"
}


Effect PdxMeshAdvancedSnow
{
	VertexShader = "VertexPdxMeshStandard"
	PixelShader = "PixelPdxMeshStandard"
	DepthStencilState = "DepthStencilStateTransparencyPassthrough"
	Defines = { "EMISSIVE" "PDX_IMPROVED_BLINN_PHONG" "RIM_LIGHT" "PDX_SNOW" }
}

Effect PdxMeshAdvancedSnowSkinned
{
	VertexShader = "VertexPdxMeshStandardSkinned"
	PixelShader = "PixelPdxMeshStandard"
	Defines = { "EMISSIVE" "PDX_IMPROVED_BLINN_PHONG" "ATLAS" "PDX_SNOW" "RIM_LIGHT"  }
}

Effect PdxMeshAdvancedSnowShadow
{
	VertexShader = "VertexPdxMeshStandardShadow"
	PixelShader = "PixelPdxMeshStandardShadow"
}

Effect PdxMeshAdvancedSnowSkinnedShadow
{
	VertexShader = "VertexPdxMeshStandardSkinnedShadow"
	PixelShader = "PixelPdxMeshStandardShadow"
}


Effect PdxMeshAdvancedSkinnedAlphaTest
{
	VertexShader = "VertexPdxMeshStandardSkinned"
	PixelShader = "PixelPdxMeshStandard"
	Defines = { "ALPHA_TEST" "ADD_COLOR" "EMISSIVE" "PDX_IMPROVED_BLINN_PHONG" }
}

Effect PdxMeshAdvancedSkinnedAlphaTestShadow
{
	VertexShader = "VertexPdxMeshStandardSkinnedShadow"
	PixelShader = "PixelPdxMeshStandardShadow"
	Defines = { "ALPHA_TEST" }
}


Effect PdxMeshAdvancedAnimSkinned
{
	VertexShader = "VertexPdxMeshStandardSkinned"
	PixelShader = "PixelPdxMeshStandard"
	Defines = { "EMISSIVE" "PDX_IMPROVED_BLINN_PHONG" "UV_ANIM" "RIM_LIGHT" }
}

Effect PdxMeshAdvancedAnimSkinnedShadow
{
	VertexShader = "VertexPdxMeshStandardSkinnedShadow"
	PixelShader = "PixelPdxMeshStandardShadow"
}


Effect PdxMeshAlphaBlend
{
	VertexShader = "VertexPdxMeshStandard"
	PixelShader = "PixelPdxMeshStandard"
	BlendState = "BlendStateAlphaTest"
}

Effect PdxMeshAlphaBlendSkinned
{
	VertexShader = "VertexPdxMeshStandardSkinned"
	PixelShader = "PixelPdxMeshStandard"
	BlendState = "BlendStateAlphaTest"
}

Effect PdxMeshAlphaBlendShadow
{
	VertexShader = "VertexPdxMeshStandardShadow"
	PixelShader = "PixelPdxMeshAlphaBlendShadow"
}

Effect PdxMeshAlphaBlendSkinnedShadow
{
	VertexShader = "VertexPdxMeshStandardSkinnedShadow"
	PixelShader = "PixelPdxMeshAlphaBlendShadow"
}


Effect PdxMeshSnow
{
	VertexShader = "VertexPdxMeshStandard"
	PixelShader = "PixelPdxMeshStandard"
	Defines = { "PDX_SNOW" "PDX_IMPROVED_BLINN_PHONG" "EMISSIVE" "RIM_LIGHT" }
}

Effect PdxMeshSnowSkinned
{
	VertexShader = "VertexPdxMeshStandardSkinned"
	PixelShader = "PixelPdxMeshStandard"
	Defines = { "PDX_SNOW" }
}

Effect PdxMeshSnowShadow
{
	VertexShader = "VertexPdxMeshStandardShadow"
	PixelShader = "PixelPdxMeshStandardShadow"
}

Effect PdxMeshSnowSkinnedShadow
{
	VertexShader = "VertexPdxMeshStandardSkinnedShadow"
	PixelShader = "PixelPdxMeshStandardShadow"
}


Effect PdxMeshBorder
{
	VertexShader = "VertexPdxMeshStandard"
	PixelShader = "PixelPdxMeshBorder"
	Defines = { "ALPHA_TEST" }
}

Effect PdxMeshBorderShadow
{
	VertexShader = "VertexPdxMeshStandardShadow"
	PixelShader = "PixelPdxMeshNoShadow"
}


Effect DebugNormal
{
	VertexShader = "VertexDebugNormal"
	PixelShader = "PixelDebugNormal"
}

Effect DebugNormalSkinned
{
	VertexShader = "VertexDebugNormalSkinned"
	PixelShader = "PixelDebugNormal"
}

Effect PdxMeshStandard_NoFoW_NoTISkinned
{
	VertexShader = "VertexPdxMeshStandardSkinned"
	PixelShader = "PixelPdxMeshStandard"
}

Effect PdxMeshStandard_NoFoW_NoTISkinnedShadow
{
	VertexShader = "VertexPdxMeshStandardSkinnedShadow"
	PixelShader = "PixelPdxMeshStandardShadow"
}

Effect PdxMeshTrain
{
	VertexShader = "VertexPdxMeshStandard"
	PixelShader = "PixelPdxMeshStandard"
	BlendState = "BlendStateAlphaTestTrain"
	Defines = { "EMISSIVE" "PDX_IMPROVED_BLINN_PHONG" "RIM_LIGHT" "TRAIN" "ALPHA_TEST" }
}

Effect PdxMeshTrainShadow
{
	VertexShader = "VertexPdxMeshStandardShadow"
	PixelShader = "PixelPdxMeshStandardShadow"
	Defines = { "TRAIN" }
}

Effect PdxMeshTrainSkinned
{
	VertexShader = "VertexPdxMeshStandardSkinned"
	PixelShader = "PixelPdxMeshStandard"
	BlendState = "BlendStateAlphaTestTrain"
	Defines = { "EMISSIVE" "PDX_IMPROVED_BLINN_PHONG" "RIM_LIGHT" "TRAIN" }
}

Effect PdxMeshTrainSkinnedShadow
{
	VertexShader = "VertexPdxMeshStandardSkinnedShadow"
	PixelShader = "PixelPdxMeshStandardShadow"
	Defines = { "TRAIN" }
}

# APDC_POLLUTION_CLOUD_BEGIN
VertexStruct VS_INPUT_APDC_CLOUD {
 float3 vPosition : POSITION;
 float3 vNormal : TEXCOORD0;
 float4 vTangent : TEXCOORD1;
 float2 vUV0 : TEXCOORD2;
}
VertexStruct VS_OUTPUT_APDC_CLOUD {
 float4 vPosition : PDX_POSITION;
 float2 vUV0 : TEXCOORD0;
 float3 vWorld : TEXCOORD1;
 float vOpacity : TEXCOORD2;
}

VertexShader = { MainCode VertexAPDCCloud [[
 VS_OUTPUT_APDC_CLOUD main(const VS_INPUT_APDC_CLOUD v) {
  VS_OUTPUT_APDC_CLOUD Out;
  float s = max(length(float3(WorldMatrix[0][0], WorldMatrix[1][0], WorldMatrix[2][0])), 0.00001);
  float4 world = mul(WorldMatrix, float4(v.vPosition / s, 1.0));
  Out.vPosition = mul(ViewProjectionMatrix, world);
  Out.vWorld = world.xyz / world.w;
  Out.vUV0 = v.vUV0;
  Out.vOpacity = saturate(s);
  return Out;
 }
]] }
PixelShader = {
 MainCode PixelAPDCCloud [[
 float4 sampleCloud(float frame, float2 uv, float bank) {
  float2 tile = float2(fmod(frame, 16.0), floor(frame / 16.0));
  if (bank > 0.5) {
   float compactFrame = frame - 59.0;
   if (frame >= 170.0) { compactFrame = 8.0 + frame - 170.0; }
   if (frame >= 247.0) { compactFrame = 16.0 + frame - 247.0; }
   tile = float2(fmod(compactFrame, 16.0), 18.0 + floor(compactFrame / 16.0));
  }
  // Remove only the transparent top/bottom padding: rows 24 through 107.
  uv = lerp(float2(0.5 / 256.0, 24.5 / 144.0), float2(255.5 / 256.0, 107.5 / 144.0), uv);
  return tex2D(DiffuseMap, (tile + uv) / float2(16.0, 20.0));
 }
 float4 sampleCloudAnimation(float frame, float2 uv, float bank) {
  float base = floor(frame);
  return lerp(sampleCloud(base, uv, bank), sampleCloud(fmod(base + 1.0, 288.0), uv, bank), frac(frame));
 }
 float4 sampleCloudPlacement(float2 cell, float2 tileUV) {
  float phase = frac(sin(dot(cell, float2(127.1, 311.7))) * 43758.5453);
  float frame = frac(vGlobalTime / 12.0 + phase) * 288.0;
  float2 uv = tileUV - cell * 0.5;
  float4 cloud = sampleCloudAnimation(frame, uv, 0.0);
  // Stretch event spacing twentyfold, keeping smoke speed and strike duration.
  float lightningTime = fmod(vGlobalTime + phase * 240.0, 240.0);
  float3 ages = lightningTime - float3(61.0, 172.0, 249.0) * (20.0 / 24.0);
  float age = ages.x;
  float flashFrame = 61.0;
  if (abs(ages.y) < abs(age)) { age = ages.y; flashFrame = 172.0; }
  if (abs(ages.z) < abs(age)) { age = ages.z; flashFrame = 249.0; }
  if (age > -2.0 / 24.0 && age < 5.0 / 24.0) {
   float sourceFrame = flashFrame + age * 24.0;
   float4 lit = sampleCloudAnimation(sourceFrame, uv, 1.0);
   float4 unlit = sampleCloudAnimation(sourceFrame, uv, 0.0);
   cloud.rgb += max(lit.rgb - unlit.rgb, 0.0);
   cloud.a = saturate(cloud.a + max(lit.a - unlit.a, 0.0));
  }
  return cloud;
 }
 float4 addCloudPlacement(float4 accumulated, float4 cloud) {
  // Accumulate premultiplied color without altering each cloud's opacity.
  accumulated.rgb += cloud.rgb * cloud.a * (1.0 - accumulated.a);
  accumulated.a += cloud.a * (1.0 - accumulated.a);
  return accumulated;
 }
 float4 main(const VS_OUTPUT_APDC_CLOUD In) : PDX_COLOR {
  float mask = tex2D(SpecularMap, In.vUV0).a;
  clip(mask - 0.001);
  // Trim transparent padding without stretching the visible cloud. Long
  // edges now meet at a 17.5 pitch; the already-tight 45 pitch stays intact.
  float2 tileUV = In.vWorld.xz / float2(90.0, 35.0);
  float2 cell = floor(tileUV * 2.0);
  float4 cloud = float4(0.0, 0.0, 0.0, 0.0);
  cloud = addCloudPlacement(cloud, sampleCloudPlacement(cell, tileUV));
  cloud = addCloudPlacement(cloud, sampleCloudPlacement(cell - float2(1.0, 0.0), tileUV));
  cloud = addCloudPlacement(cloud, sampleCloudPlacement(cell - float2(0.0, 1.0), tileUV));
  cloud = addCloudPlacement(cloud, sampleCloudPlacement(cell - float2(1.0, 1.0), tileUV));
  cloud.rgb /= max(cloud.a, 0.00001);
  cloud.a *= mask * In.vOpacity;
  clip(cloud.a - 0.0005);
  cloud.rgb = max(cloud.rgb, 0.0);
  return cloud;
 }
 ]]
 MainCode PixelAPDCCloudDebug [[
 float4 main(const VS_OUTPUT_APDC_CLOUD In) : PDX_COLOR { return float4(1.0, 0.0, 0.5, In.vOpacity * 0.8); }
 ]]
 MainCode PixelAPDCCloudNoShadow [[
 float4 main(const VS_OUTPUT_APDC_CLOUD In) : PDX_COLOR { clip(-1.0); return float4(0.0, 0.0, 0.0, 0.0); }
 ]]
}
BlendState APDCCloudBlend { BlendEnable = yes SourceBlend = "SRC_ALPHA" DestBlend = "INV_SRC_ALPHA" WriteMask = "RED|GREEN|BLUE" }
DepthStencilState APDCCloudDepth { DepthEnable = yes DepthWriteMask = "DEPTH_WRITE_ZERO" }
RasterizerState APDCCloudRaster { FillMode = "FILL_SOLID" CullMode = "CULL_NONE" FrontCCW = no }
Effect APDC_PollutionCloud {
 VertexShader = "VertexAPDCCloud" PixelShader = "PixelAPDCCloud"
 BlendState = "APDCCloudBlend" DepthStencilState = "APDCCloudDepth" RasterizerState = "APDCCloudRaster"
}
Effect APDC_PollutionCloudDebug {
 VertexShader = "VertexAPDCCloud" PixelShader = "PixelAPDCCloudDebug"
 BlendState = "APDCCloudBlend" DepthStencilState = "APDCCloudDepth" RasterizerState = "APDCCloudRaster"
}
Effect APDC_PollutionCloudShadow { VertexShader = "VertexAPDCCloud" PixelShader = "PixelAPDCCloudNoShadow" }
Effect APDC_PollutionCloudDebugShadow { VertexShader = "VertexAPDCCloud" PixelShader = "PixelAPDCCloudNoShadow" }

# APDC_POLLUTION_CLOUD_END
# APDC_ISOLATION_WALL_BEGIN
VertexShader = { MainCode VertexAPDCIsolationWall [[
		
		VS_OUTPUT_PDXMESHSTANDARD main( const VS_INPUT_PDXMESHSTANDARD v )
		{
		  	VS_OUTPUT_PDXMESHSTANDARD Out;
					
			float s = max(length(float3(WorldMatrix[0][0],WorldMatrix[1][0],WorldMatrix[2][0])),0.00001);
 float3 wallPosition = v.vPosition.xyz; wallPosition.x += 2.17200 * (1.0-s);
 float4 vPosition = float4(wallPosition / s,1.0);
			Out.vNormal = normalize( mul( CastTo3x3( WorldMatrix ), v.vNormal ) );
			Out.vTangent = normalize( mul( CastTo3x3( WorldMatrix ), v.vTangent.xyz ) );
			Out.vBitangent = normalize( cross( Out.vNormal, Out.vTangent ) * v.vTangent.w );
		
			Out.vPosition = mul( WorldMatrix, vPosition );
			Out.vPos_Height.xyz = Out.vPosition.xyz;
			Out.vPos_Height.w = v.vPosition.y;
			Out.vPos_Height /= WorldMatrix[3][3];
			Out.vPosition = mul( ViewProjectionMatrix, Out.vPosition );
			
			Out.vUV0 = v.vUV0;
#ifdef PDX_MESH_UV1
			Out.vUV1 = v.vUV1;
#else
			Out.vUV1 = v.vUV0;
#endif
		
			Out.vUV1 = float2((v.vPosition.x + 2.17200) / 4.34400, s);
 return Out;
		}
	]] MainCode VertexAPDCIsolationWallShadow [[
		
		VS_OUTPUT_PDXMESHSHADOW main( const VS_INPUT_PDXMESHSTANDARD v )
		{
		  	VS_OUTPUT_PDXMESHSHADOW Out;
			float s = max(length(float3(WorldMatrix[0][0],WorldMatrix[1][0],WorldMatrix[2][0])),0.00001);
 float3 wallPosition = v.vPosition.xyz; wallPosition.x += 2.17200 * (1.0-s);
 float4 vPosition = float4(wallPosition / s,1.0);
			Out.vPosition = mul( WorldMatrix, vPosition );
			Out.vPosition = mul( ViewProjectionMatrix, Out.vPosition );
			Out.vDepthUV0 = float4( Out.vPosition.zw, float2((v.vPosition.x + 2.17200) / 4.34400,s) );
			return Out;
		}
	]] }
PixelShader = { MainCode PixelAPDCIsolationWall [[
		float3 ApplyWallSnowMesh( float3 vColor, float3 vPos, inout float3 vNormal, float4 vFoWColor, out float vSnowAlpha )
		{
			float vIsSnow = GetSnow( vFoWColor );
			float vSnowFade = saturate( saturate( vNormal.y - saturate( 1.0f - vIsSnow ) )*vIsSnow*5.5f*saturate( ( vNormal.y - 0.5f ) * 1000.0f ) );
						
			float vOpacity = cam_distance( SNOW_CAM_MIN, SNOW_CAM_MAX );
			vOpacity = SNOW_OPACITY_MIN + vOpacity * ( SNOW_OPACITY_MAX - SNOW_OPACITY_MIN );
			
			vColor = lerp( vColor, SNOW_COLOR, vSnowFade * vOpacity );
			vSnowAlpha = saturate( vIsSnow * 1.5f ) * vOpacity;
			
			//vNormal.y += 0.5f * vSnowFade;
			//vNormal = normalize( vNormal );
			
			return vColor;
		}

		float4 main( VS_OUTPUT_PDXMESHSTANDARD In ) : PDX_COLOR
		{
			clip(In.vUV1.y - In.vUV1.x); clip(In.vUV1.x);
 float2 vUV0 = In.vUV0;

		#ifdef UV_ANIM
			const float SPEED_SCALE = 2.0f;
			float t = frac(vGlobalTime * vUVAnimSpeed * SPEED_SCALE);
			vUV0.y += t;
		#endif
		
		#ifdef ATLAS
			float4 vDiffuse = tex2D( DiffuseMap, (vUV0 + AtlasCoordinate.xy) / AtlasCoordinate.zw );
		#else
			float4 vDiffuse = tex2D( DiffuseMap, vUV0 );
		#endif	

		#ifdef ALPHA_TEST
			clip(vDiffuse.a - 1.0);
		#endif
		
			float3 vPos = In.vPos_Height.xyz;
		
			float3 vColor = vDiffuse.rgb;
			float3 vInNormal = normalize( In.vNormal );
			float4 vProperties = tex2D( SpecularMap, vUV0 );
			
			LightingProperties lightingProperties;
			
		#ifdef PDX_IMPROVED_BLINN_PHONG
			float4 vNormalMap = tex2D( NormalMap, vUV0 );
			
			#ifdef EMISSIVE
				float vEmissive = vNormalMap.b;
			#endif
			float3 vNormalSample =  UnpackRRxGNormal(vNormalMap);
			
			lightingProperties._Glossiness = vProperties.a;
		#else
			#ifdef EMISSIVE
				float vEmissive = vProperties.b;
			#endif
			float3 vNormalSample = UnpackNormal( NormalMap, vUV0 );
			
			lightingProperties._SpecularColor = vec3(vProperties.a);
			#ifdef GLOSSINESS
				lightingProperties._Glossiness = vProperties.g * 2048.0 * vProperties.g + 0.00001; // Small epsilon to avoid 0^0
			#else
				lightingProperties._Glossiness = SPECULAR_WIDTH;
			#endif
		#endif
		
			lightingProperties._NonLinearGlossiness = GetNonLinearGlossiness(lightingProperties._Glossiness);
		
			float3x3 TBN = Create3x3( normalize( In.vTangent ), normalize( In.vBitangent ), vInNormal );
			float3 vNormal = normalize(mul( vNormalSample, TBN ));
			
			// self shadowing
			float fShadowTerm = 1.0f;//CalculateShadowCascaded(vPos, ShadowMap);
			//fShadowTerm = (1.0f - SHADOW_WEIGHT_MESH) + SHADOW_WEIGHT_MESH * fShadowTerm;

			float vSnowAlpha = 0;
		#ifdef PDX_SNOW
			float4 vFoWColor = GetMudSnowColor( vPos, SnowMudData );
			vColor = ApplyWallSnowMesh( vColor, vPos, vNormal, vFoWColor, vSnowAlpha );	
		#endif

		#ifdef PDX_GRADIENT_BORDERS
			// Gradient Borders
			float2 map_uv = float2( ( ( vPos.x+0.5f ) / MAP_SIZE_X ), ( ( vPos.z+0.5f-MAP_SIZE_Y ) / -MAP_SIZE_Y ));
			
			float vBloomAlpha = 0.0f;
			gradient_border_apply( vColor.rgb, vNormal, map_uv, GradientBorderChannel1, GradientBorderChannel2, 1.0f, vGBCamDistOverride_GBOutlineCutoff.zw, vGBCamDistOverride_GBOutlineCutoff.xy, vBloomAlpha );

			// Secondary color mask
			secondary_color_mask( vColor.rgb, vNormal, map_uv, ProvinceSecondaryColorMap, vBloomAlpha );	
		#endif
		
			lightingProperties._WorldSpacePos = vPos;
			lightingProperties._ToCameraDir = normalize(vCamPos - vPos);
			lightingProperties._Normal = vNormal;

		#ifdef PDX_IMPROVED_BLINN_PHONG
			float SpecRemapped = vProperties.g * vProperties.g * 0.4;
			float MetalnessRemapped = 1.0 - (1.0 - vProperties.b) * (1.0 - vProperties.b);
			lightingProperties._Diffuse = MetalnessToDiffuse(MetalnessRemapped, vColor);
			lightingProperties._SpecularColor = MetalnessToSpec(MetalnessRemapped, vColor, SpecRemapped);
		#else
			lightingProperties._Diffuse = vColor;
		#endif
			
			float3 diffuseLight = vec3(0.0);
			float3 specularLight = vec3(0.0);
			CalculateSunLight(lightingProperties, fShadowTerm, diffuseLight, specularLight);
			CalculatePointLights(lightingProperties, LightDataMap, LightIndexMap, diffuseLight, specularLight);
		
		#ifdef PDX_IMPROVED_BLINN_PHONG
			float3 vEyeDir = normalize( vPos - vCamPos.xyz );
			float3 reflection = reflect( vEyeDir, vNormal );
			float MipmapIndex = GetEnvmapMipLevel(lightingProperties._Glossiness); 
			
			float3 reflectiveColor = texCUBElod( EnvironmentMap, float4(reflection, MipmapIndex) ).rgb * CubemapIntensity;
			specularLight += reflectiveColor * FresnelGlossy(lightingProperties._SpecularColor, -vEyeDir, lightingProperties._Normal, lightingProperties._Glossiness);
		#endif
		
		#ifdef PDX_SNOW
			vColor = ComposeLightSnow(lightingProperties, diffuseLight, specularLight, vSnowAlpha);
		#else
			vColor = ComposeLightMesh(lightingProperties, diffuseLight, specularLight, vSnowAlpha);
		#endif

			float3 vGlobalNormal = CalcGlobeNormal( vPos.xz );

			float alpha = 0.0f;
		#ifdef EMISSIVE
			float vDayNightFactor = DayNightFactor( vGlobalNormal );
			vEmissive = vEmissive * vDayNightFactor;
			//vColor = lerp( vColor, float3(1,0.7,0), vEmissive * vDayNightFactor );	
			vColor = lerp( vColor, vDiffuse.rgb, vEmissive );
			alpha = vEmissive;
		#endif
		
			float FogColorFactor = 0.0;
			float FogAlphaFactor = 0.0;
			GetFogFactors( FogColorFactor, FogAlphaFactor, vPos, 0.0 /*In.vPos_Height.w * 1.0 + 2.5*/, FOWNoise, FOWHeight, IntelMap);
			vColor = ApplyFOW( vColor, FogColorFactor, min( FogAlphaFactor, NegFogMultiplier ) );

			vColor.rgb = ApplyDistanceFog( vColor.rgb, vPos );			
			vColor.rgb = DayNight( vColor.rgb, vGlobalNormal );

/*		#ifdef RIM_LIGHT
			float vRim = smoothstep( RIM_START, RIM_END, 1.0f - dot( vInNormal, lightingProperties._ToCameraDir ) );
			vColor.rgb = lerp( vColor.rgb, RIM_COLOR.rgb, vRim );
		#endif	
*/			

			DebugReturn(vColor, lightingProperties, fShadowTerm);
			
		#ifdef TRAIN
			alpha = TrainColor.a;
			vColor *= TrainColor.rgb;
			float2 toPos = vPos.xz - TrainAlphaStart;
			float cosPos2d = dot( normalize( toPos ), TrainAlphaDir );
			float clipalpha = step( 0.0f, cosPos2d );
			float smoothalpha = smoothstep( 0.0f, 2.5f, length( toPos ) );

			alpha *= clipalpha * smoothalpha;

			return float4(vColor, alpha);
		#else
			return float4(vColor, max(alpha, MinMeshAlpha));
		#endif
		}
	]] MainCode PixelAPDCIsolationWallShadow [[
			
		float4 main( VS_OUTPUT_PDXMESHSHADOW In ) : PDX_COLOR
		{
			clip(In.vDepthUV0.w-In.vDepthUV0.z); clip(In.vDepthUV0.z);
 return float4( In.vDepthUV0.xxx / In.vDepthUV0.y, 1.0f );
		}
	]] }
Effect APDC_IsolationWall { VertexShader = "VertexAPDCIsolationWall" PixelShader = "PixelAPDCIsolationWall" Defines = { "EMISSIVE" } DepthStencilState = "DepthStencilStateDisableTransparencyPassthrough" }
Effect APDC_IsolationWallShadow { VertexShader = "VertexAPDCIsolationWallShadow" PixelShader = "PixelAPDCIsolationWallShadow" }
Effect APDC_IsolationPillar { VertexShader = "VertexPdxMeshStandard" PixelShader = "PixelPdxMeshStandard" Defines = { "EMISSIVE" } DepthStencilState = "DepthStencilStateDisableTransparencyPassthrough" }
Effect APDC_IsolationPillarShadow { VertexShader = "VertexPdxMeshStandardShadow" PixelShader = "PixelPdxMeshStandardShadow" }

# Shared endpoint heights; native center terrain must not re-anchor each tile.
VertexShader = { MainCode VertexAPDC_IsolationWallJoined [[
		
		VS_OUTPUT_PDXMESHSTANDARD main( const VS_INPUT_PDXMESHSTANDARD v )
		{
		  	VS_OUTPUT_PDXMESHSTANDARD Out;
					
			// A yaw leaves the vertical diagonal equal to the uniform instance scale.
 float s = max(WorldMatrix[1][1],0.00001);
 float heightByte, endDelta;
 float fraction = 1.0;
 if (v.vUV1.x < 0.0) {
   float pair = floor((s-1.0)*8192.0+0.5);
   heightByte = floor(pair/256.0);
   endDelta = pair-heightByte*256.0-heightByte;
 } else {
   float metadata = v.vUV1.y;
   float levels = floor(metadata/16384.0);
   float lowBits = metadata-levels*16384.0;
   float qBits = floor(lowBits/256.0);
   float packed = (s-1.0)*24.0;
   float slot = floor(packed);
   float hIndex = floor((slot+0.5)/levels);
   heightByte = hIndex+lowBits-qBits*256.0;
   float quotient = slot-hIndex*levels+qBits-32.0;
   endDelta = quotient*20.0+v.vUV1.x;
   fraction = clamp((packed-slot-0.01)/0.98,0.00001,1.0);
 }
 float baseHeight = heightByte*0.1-0.04;
float t = (v.vPosition.x+2.17200)/(4.34400*fraction);
 float grade = endDelta*0.1/(4.34400*fraction);
 float3 localPosition = v.vPosition.xyz;
 localPosition.x += 2.17200*(1.0-fraction);
 float3 localNormal = float3(v.vNormal.x-grade*v.vNormal.y,v.vNormal.yz);
 float3 localTangent = float3(v.vTangent.x,v.vTangent.y+grade*v.vTangent.x,v.vTangent.z);
 float joinedY = baseHeight+v.vPosition.y+t*endDelta*0.1;
float4 vPosition = float4(localPosition/s,1.0);
			Out.vNormal = normalize( mul( CastTo3x3( WorldMatrix ), localNormal ) );
			Out.vTangent = normalize( mul( CastTo3x3( WorldMatrix ), localTangent ) );
			Out.vBitangent = normalize( cross( Out.vNormal, Out.vTangent ) * v.vTangent.w );
		
			Out.vPosition = mul( WorldMatrix, vPosition );
 Out.vPosition.y = joinedY;
			Out.vPos_Height.xyz = Out.vPosition.xyz;
			Out.vPos_Height.w = v.vPosition.y;
			Out.vPos_Height /= WorldMatrix[3][3];
			Out.vPosition = mul( ViewProjectionMatrix, Out.vPosition );
			
			Out.vUV0 = v.vUV0;
#ifdef PDX_MESH_UV1
			Out.vUV1 = v.vUV1;
#else
			Out.vUV1 = v.vUV0;
#endif
		
			Out.vUV1 = float2((v.vPosition.x+2.17200)/4.34400,fraction);
 return Out;
		}
	]] MainCode VertexAPDC_IsolationWallJoinedShadow [[
		
		VS_OUTPUT_PDXMESHSHADOW main( const VS_INPUT_PDXMESHSTANDARD v )
		{
		  	VS_OUTPUT_PDXMESHSHADOW Out;
			// A yaw leaves the vertical diagonal equal to the uniform instance scale.
 float s = max(WorldMatrix[1][1],0.00001);
 float heightByte, endDelta;
 float fraction = 1.0;
 if (v.vUV1.x < 0.0) {
   float pair = floor((s-1.0)*8192.0+0.5);
   heightByte = floor(pair/256.0);
   endDelta = pair-heightByte*256.0-heightByte;
 } else {
   float metadata = v.vUV1.y;
   float levels = floor(metadata/16384.0);
   float lowBits = metadata-levels*16384.0;
   float qBits = floor(lowBits/256.0);
   float packed = (s-1.0)*24.0;
   float slot = floor(packed);
   float hIndex = floor((slot+0.5)/levels);
   heightByte = hIndex+lowBits-qBits*256.0;
   float quotient = slot-hIndex*levels+qBits-32.0;
   endDelta = quotient*20.0+v.vUV1.x;
   fraction = clamp((packed-slot-0.01)/0.98,0.00001,1.0);
 }
 float baseHeight = heightByte*0.1-0.04;
float t = (v.vPosition.x+2.17200)/(4.34400*fraction);
 float grade = endDelta*0.1/(4.34400*fraction);
 float3 localPosition = v.vPosition.xyz;
 localPosition.x += 2.17200*(1.0-fraction);
 float3 localNormal = float3(v.vNormal.x-grade*v.vNormal.y,v.vNormal.yz);
 float3 localTangent = float3(v.vTangent.x,v.vTangent.y+grade*v.vTangent.x,v.vTangent.z);
 float joinedY = baseHeight+v.vPosition.y+t*endDelta*0.1;
float4 vPosition = float4(localPosition/s,1.0);
			Out.vPosition = mul( WorldMatrix, vPosition );
 Out.vPosition.y = joinedY;
			Out.vPosition = mul( ViewProjectionMatrix, Out.vPosition );
			Out.vDepthUV0 = float4( Out.vPosition.zw, float2((v.vPosition.x+2.17200)/4.34400,fraction) );
			return Out;
		}
	]] }
Effect APDC_IsolationWallJoined { VertexShader = "VertexAPDC_IsolationWallJoined" PixelShader = "PixelAPDCIsolationWall" Defines = { "EMISSIVE" "PDX_MESH_UV1" } DepthStencilState = "DepthStencilStateDisableTransparencyPassthrough" }
Effect APDC_IsolationWallJoinedShadow { VertexShader = "VertexAPDC_IsolationWallJoinedShadow" PixelShader = "PixelAPDCIsolationWallShadow" Defines = { "PDX_MESH_UV1" } }

VertexShader = { MainCode VertexAPDC_IsolationPillarJoined [[
		
		VS_OUTPUT_PDXMESHSTANDARD main( const VS_INPUT_PDXMESHSTANDARD v )
		{
		  	VS_OUTPUT_PDXMESHSTANDARD Out;
					
			float s = max(length(float3(WorldMatrix[0][0],WorldMatrix[1][0],WorldMatrix[2][0])),0.00001);
 float packed = (s-1.0)*16.0;
 float heightByte = floor(packed+0.0001);
 float fraction = clamp(2.0*(packed-heightByte-0.25),0.00001,1.0);
 float baseHeight = heightByte*0.1-0.04;
float3 localPosition = v.vPosition.xyz;
 float3 localNormal = v.vNormal;
 float3 localTangent = v.vTangent.xyz;
 float joinedY = baseHeight+v.vPosition.y;
float4 vPosition = float4(localPosition/s,1.0);
			Out.vNormal = normalize( mul( CastTo3x3( WorldMatrix ), localNormal ) );
			Out.vTangent = normalize( mul( CastTo3x3( WorldMatrix ), localTangent ) );
			Out.vBitangent = normalize( cross( Out.vNormal, Out.vTangent ) * v.vTangent.w );
		
			Out.vPosition = mul( WorldMatrix, vPosition );
 Out.vPosition.y = joinedY;
			Out.vPos_Height.xyz = Out.vPosition.xyz;
			Out.vPos_Height.w = v.vPosition.y;
			Out.vPos_Height /= WorldMatrix[3][3];
			Out.vPosition = mul( ViewProjectionMatrix, Out.vPosition );
			
			Out.vUV0 = v.vUV0;
#ifdef PDX_MESH_UV1
			Out.vUV1 = v.vUV1;
#else
			Out.vUV1 = v.vUV0;
#endif
		
			return Out;
		}
	]] MainCode VertexAPDC_IsolationPillarJoinedShadow [[
		
		VS_OUTPUT_PDXMESHSHADOW main( const VS_INPUT_PDXMESHSTANDARD v )
		{
		  	VS_OUTPUT_PDXMESHSHADOW Out;
			float s = max(length(float3(WorldMatrix[0][0],WorldMatrix[1][0],WorldMatrix[2][0])),0.00001);
 float packed = (s-1.0)*16.0;
 float heightByte = floor(packed+0.0001);
 float fraction = clamp(2.0*(packed-heightByte-0.25),0.00001,1.0);
 float baseHeight = heightByte*0.1-0.04;
float3 localPosition = v.vPosition.xyz;
 float3 localNormal = v.vNormal;
 float3 localTangent = v.vTangent.xyz;
 float joinedY = baseHeight+v.vPosition.y;
float4 vPosition = float4(localPosition/s,1.0);
			Out.vPosition = mul( WorldMatrix, vPosition );
 Out.vPosition.y = joinedY;
			Out.vPosition = mul( ViewProjectionMatrix, Out.vPosition );
			Out.vDepthUV0 = float4( Out.vPosition.zw, v.vUV0 );
			return Out;
		}
	]] }
Effect APDC_IsolationPillarJoined { VertexShader = "VertexAPDC_IsolationPillarJoined" PixelShader = "PixelPdxMeshStandard" Defines = { "EMISSIVE" "PDX_MESH_UV1" } DepthStencilState = "DepthStencilStateDisableTransparencyPassthrough" }
Effect APDC_IsolationPillarJoinedShadow { VertexShader = "VertexAPDC_IsolationPillarJoinedShadow" PixelShader = "PixelPdxMeshStandardShadow" Defines = { "PDX_MESH_UV1" } }
# APDC_ISOLATION_WALL_END
# APDC_CITY_STREET_GRID_BEGIN
VertexShader = {
Samplers = {
    CityTerrainAndSpec = {
        Index = 1
        MagFilter = "Point"
        MinFilter = "Point"
        MipFilter = "None"
        AddressU = "Wrap"
        AddressV = "Clamp"
    }
}
Code [[
#ifdef APDC_CITY_HEIGHT_ANCHORS

float4 APDCCityHeightTexel(float address)
{
    float row = floor(address / 512.0f);
    float2 texel = float2(address - row * 512.0f, row);
    return tex2Dlod(CityTerrainAndSpec, float4((texel + 0.5f) / float2(512.0f, 1024.0f), 0.0f, 0.0f));
}

float APDCCityHeightPixel(float pageStart, float2 localPos)
{
    float2 texel = floor(localPos * 0.5f);
    float2 parity = localPos - texel * 2.0f;
    float4 packed = APDCCityHeightTexel(pageStart + texel.y * 6.0f + texel.x);
    return lerp(lerp(packed.r, packed.g, parity.x), lerp(packed.b, packed.a, parity.x), parity.y);
}

float APDCCityBuildingAltitude(float2 anchor)
{
    float2 gridPos = float2(anchor.x - floor(anchor.x / MAP_SIZE_X) * MAP_SIZE_X,
                           clamp(MAP_SIZE_Y - anchor.y - 1.0f, 0.0f, MAP_SIZE_Y - 1.0f));
    float2 base = floor(gridPos);
    float2 blend = frac(gridPos);
    float2 page = floor(base / 10.0f);
    float ordinal = page.y * 512.0f + page.x;
    float address = floor(ordinal * 0.5f);
    float4 indexColor = floor(APDCCityHeightTexel(address) * 255.0f + 0.5f);
    float pageNumber = lerp(dot(indexColor.rg, float2(1.0f, 256.0f)),
                            dot(indexColor.ba, float2(1.0f, 256.0f)), ordinal - 2.0f * address);
    if (pageNumber < 1.0f)
        return -1.0f;
    float pageStart = 65536.0f + (pageNumber - 1.0f) * 36.0f;
    float2 localPos = base - page * 10.0f + 1.0f;
    float nw = APDCCityHeightPixel(pageStart, localPos);
    float ne = APDCCityHeightPixel(pageStart, localPos + float2(1.0f, 0.0f));
    float sw = APDCCityHeightPixel(pageStart, localPos + float2(0.0f, 1.0f));
    float se = APDCCityHeightPixel(pageStart, localPos + float2(1.0f, 1.0f));
    return lerp(lerp(nw, ne, blend.x), lerp(sw, se, blend.x), blend.y) * 25.5f;
}

#endif
]]
MainCode VertexAPDCCityBuildings [[
		
		VS_OUTPUT_PDXMESHSTANDARD main( const VS_INPUT_PDXMESHSTANDARD v )
		{
		  	VS_OUTPUT_PDXMESHSTANDARD Out;
			Out.vNormal = normalize( v.vNormal );
			Out.vTangent = normalize( v.vTangent.xyz );
			Out.vBitangent = normalize( cross( Out.vNormal, Out.vTangent ) * v.vTangent.w );
		
			
    float4 origin = mul(WorldMatrix, float4(0.0f, 0.0f, 0.0f, 1.0f));
    float scale = length(float3(WorldMatrix[0][1], WorldMatrix[1][1], WorldMatrix[2][1]));
    Out.vPosition = origin + float4(scale * v.vPosition.xyz, 0.0f);
    float altitude = APDCCityBuildingAltitude(origin.xz + scale * v.vUV1);
    if (altitude > 0.01f && abs(altitude - origin.y) <= 3.0f)
        Out.vPosition.y = altitude + scale * v.vPosition.y;

			Out.vPos_Height.xyz = Out.vPosition.xyz;
			Out.vPos_Height.w = v.vPosition.y;
			Out.vPos_Height /= WorldMatrix[3][3];
			Out.vPosition = mul( ViewProjectionMatrix, Out.vPosition );
			
			Out.vUV0 = v.vUV0;
#ifdef PDX_MESH_UV1
			Out.vUV1 = v.vUV1;
#else
			Out.vUV1 = v.vUV0;
#endif
		
			return Out;
		}
	]]
MainCode VertexAPDCCityBuildingsShadow [[
		
		VS_OUTPUT_PDXMESHSHADOW main( const VS_INPUT_PDXMESHSTANDARD v )
		{
		  	VS_OUTPUT_PDXMESHSHADOW Out;
			
    float4 origin = mul(WorldMatrix, float4(0.0f, 0.0f, 0.0f, 1.0f));
    float scale = length(float3(WorldMatrix[0][1], WorldMatrix[1][1], WorldMatrix[2][1]));
    Out.vPosition = origin + float4(scale * v.vPosition.xyz, 0.0f);
    float altitude = APDCCityBuildingAltitude(origin.xz + scale * v.vUV1);
    if (altitude > 0.01f && abs(altitude - origin.y) <= 3.0f)
        Out.vPosition.y = altitude + scale * v.vPosition.y;

			Out.vPosition = mul( ViewProjectionMatrix, Out.vPosition );
			Out.vDepthUV0 = float4( Out.vPosition.zw, v.vUV0 );
			return Out;
		}
	]]
}
PixelShader = { MainCode PixelAPDCCityBuildings [[
		float3 ApplySnowMesh( float3 vColor, float3 vPos, inout float3 vNormal, float4 vFoWColor, out float vSnowAlpha )
		{
			float vIsSnow = GetSnow( vFoWColor );
			float vSnowFade = saturate( saturate( vNormal.y - saturate( 1.0f - vIsSnow ) )*vIsSnow*5.5f*saturate( ( vNormal.y - 0.5f ) * 1000.0f ) );
						
			float vOpacity = cam_distance( SNOW_CAM_MIN, SNOW_CAM_MAX );
			vOpacity = SNOW_OPACITY_MIN + vOpacity * ( SNOW_OPACITY_MAX - SNOW_OPACITY_MIN );
			
			vColor = lerp( vColor, SNOW_COLOR, vSnowFade * vOpacity );
			vSnowAlpha = saturate( vIsSnow * 1.5f ) * vOpacity;
			
			//vNormal.y += 0.5f * vSnowFade;
			//vNormal = normalize( vNormal );
			
			return vColor;
		}

		float4 main( VS_OUTPUT_PDXMESHSTANDARD In ) : PDX_COLOR
		{
			float2 vUV0 = In.vUV0;

		#ifdef UV_ANIM
			const float SPEED_SCALE = 2.0f;
			float t = frac(vGlobalTime * vUVAnimSpeed * SPEED_SCALE);
			vUV0.y += t;
		#endif
		
		#ifdef ATLAS
			float4 vDiffuse = tex2D( DiffuseMap, (vUV0 + AtlasCoordinate.xy) / AtlasCoordinate.zw );
		#else
			float4 vDiffuse = tex2D( DiffuseMap, vUV0 );
		#endif	

		#ifdef ALPHA_TEST
			clip(vDiffuse.a - 1.0);
		#endif
		
			float3 vPos = In.vPos_Height.xyz;
		
			float3 vColor = vDiffuse.rgb;
			float3 vInNormal = normalize( In.vNormal );
			float4 vProperties = tex2D( SpecularMap,
        (128.0f * vUV0 + float2(0.0f, 896.0f)) / float2(512.0f, 1024.0f) );
			
			LightingProperties lightingProperties;
			
		#ifdef PDX_IMPROVED_BLINN_PHONG
			float4 vNormalMap = tex2D( NormalMap, vUV0 );
			
			#ifdef EMISSIVE
				float vEmissive = vNormalMap.b;
			#endif
			float3 vNormalSample =  UnpackRRxGNormal(vNormalMap);
			
			lightingProperties._Glossiness = vProperties.a;
		#else
			#ifdef EMISSIVE
				float vEmissive = vProperties.b;
			#endif
			float3 vNormalSample = UnpackNormal( NormalMap, vUV0 );
			
			lightingProperties._SpecularColor = vec3(vProperties.a);
			#ifdef GLOSSINESS
				lightingProperties._Glossiness = vProperties.g * 2048.0 * vProperties.g + 0.00001; // Small epsilon to avoid 0^0
			#else
				lightingProperties._Glossiness = SPECULAR_WIDTH;
			#endif
		#endif
		
			lightingProperties._NonLinearGlossiness = GetNonLinearGlossiness(lightingProperties._Glossiness);
		
			float3x3 TBN = Create3x3( normalize( In.vTangent ), normalize( In.vBitangent ), vInNormal );
			float3 vNormal = normalize(mul( vNormalSample, TBN ));
			
			// self shadowing
			float fShadowTerm = 1.0f;//CalculateShadowCascaded(vPos, ShadowMap);
			//fShadowTerm = (1.0f - SHADOW_WEIGHT_MESH) + SHADOW_WEIGHT_MESH * fShadowTerm;

			float vSnowAlpha = 0;
		#ifdef PDX_SNOW
			float4 vFoWColor = GetMudSnowColor( vPos, SnowMudData );
			vColor = ApplySnowMesh( vColor, vPos, vNormal, vFoWColor, vSnowAlpha );	
		#endif

		#ifdef PDX_GRADIENT_BORDERS
			// Gradient Borders
			float2 map_uv = float2( ( ( vPos.x+0.5f ) / MAP_SIZE_X ), ( ( vPos.z+0.5f-MAP_SIZE_Y ) / -MAP_SIZE_Y ));
			
			float vBloomAlpha = 0.0f;
			gradient_border_apply( vColor.rgb, vNormal, map_uv, GradientBorderChannel1, GradientBorderChannel2, 1.0f, vGBCamDistOverride_GBOutlineCutoff.zw, vGBCamDistOverride_GBOutlineCutoff.xy, vBloomAlpha );

			// Secondary color mask
			secondary_color_mask( vColor.rgb, vNormal, map_uv, ProvinceSecondaryColorMap, vBloomAlpha );	
		#endif
		
			lightingProperties._WorldSpacePos = vPos;
			lightingProperties._ToCameraDir = normalize(vCamPos - vPos);
			lightingProperties._Normal = vNormal;

		#ifdef PDX_IMPROVED_BLINN_PHONG
			float SpecRemapped = vProperties.g * vProperties.g * 0.4;
			float MetalnessRemapped = 1.0 - (1.0 - vProperties.b) * (1.0 - vProperties.b);
			lightingProperties._Diffuse = MetalnessToDiffuse(MetalnessRemapped, vColor);
			lightingProperties._SpecularColor = MetalnessToSpec(MetalnessRemapped, vColor, SpecRemapped);
		#else
			lightingProperties._Diffuse = vColor;
		#endif
			
			float3 diffuseLight = vec3(0.0);
			float3 specularLight = vec3(0.0);
			CalculateSunLight(lightingProperties, fShadowTerm, diffuseLight, specularLight);
			CalculatePointLights(lightingProperties, LightDataMap, LightIndexMap, diffuseLight, specularLight);
		
		#ifdef PDX_IMPROVED_BLINN_PHONG
			float3 vEyeDir = normalize( vPos - vCamPos.xyz );
			float3 reflection = reflect( vEyeDir, vNormal );
			float MipmapIndex = GetEnvmapMipLevel(lightingProperties._Glossiness); 
			
			float3 reflectiveColor = texCUBElod( EnvironmentMap, float4(reflection, MipmapIndex) ).rgb * CubemapIntensity;
			specularLight += reflectiveColor * FresnelGlossy(lightingProperties._SpecularColor, -vEyeDir, lightingProperties._Normal, lightingProperties._Glossiness);
		#endif
		
		#ifdef PDX_SNOW
			vColor = ComposeLightSnow(lightingProperties, diffuseLight, specularLight, vSnowAlpha);
		#else
			vColor = ComposeLightMesh(lightingProperties, diffuseLight, specularLight, vSnowAlpha);
		#endif

			float3 vGlobalNormal = CalcGlobeNormal( vPos.xz );

			float alpha = 0.0f;
		#ifdef EMISSIVE
			float vDayNightFactor = DayNightFactor( vGlobalNormal );
			vEmissive = vEmissive * vDayNightFactor;
			//vColor = lerp( vColor, float3(1,0.7,0), vEmissive * vDayNightFactor );	
			vColor = lerp( vColor, vDiffuse.rgb, vEmissive );
			alpha = vEmissive;
		#endif
		
			float FogColorFactor = 0.0;
			float FogAlphaFactor = 0.0;
			GetFogFactors( FogColorFactor, FogAlphaFactor, vPos, 0.0 /*In.vPos_Height.w * 1.0 + 2.5*/, FOWNoise, FOWHeight, IntelMap);
			vColor = ApplyFOW( vColor, FogColorFactor, min( FogAlphaFactor, NegFogMultiplier ) );

			vColor.rgb = ApplyDistanceFog( vColor.rgb, vPos );			
			vColor.rgb = DayNight( vColor.rgb, vGlobalNormal );

/*		#ifdef RIM_LIGHT
			float vRim = smoothstep( RIM_START, RIM_END, 1.0f - dot( vInNormal, lightingProperties._ToCameraDir ) );
			vColor.rgb = lerp( vColor.rgb, RIM_COLOR.rgb, vRim );
		#endif	
*/			

			DebugReturn(vColor, lightingProperties, fShadowTerm);
			
		#ifdef TRAIN
			alpha = TrainColor.a;
			vColor *= TrainColor.rgb;
			float2 toPos = vPos.xz - TrainAlphaStart;
			float cosPos2d = dot( normalize( toPos ), TrainAlphaDir );
			float clipalpha = step( 0.0f, cosPos2d );
			float smoothalpha = smoothstep( 0.0f, 2.5f, length( toPos ) );

			alpha *= clipalpha * smoothalpha;

			return float4(vColor, alpha);
		#else
			return float4(vColor, max(alpha, MinMeshAlpha));
		#endif
		}
	]] }
Effect APDC_CityBuildings {
    VertexShader = "VertexAPDCCityBuildings"
    PixelShader = "PixelAPDCCityBuildings"
    DepthStencilState = "DepthStencilStateTransparencyPassthrough"
    Defines = { "EMISSIVE" "PDX_IMPROVED_BLINN_PHONG" "RIM_LIGHT" "PDX_SNOW" "PDX_MESH_UV1" "APDC_CITY_HEIGHT_ANCHORS" }
}
Effect APDC_CityBuildingsShadow {
    VertexShader = "VertexAPDCCityBuildingsShadow"
    PixelShader = "PixelPdxMeshStandardShadow"
    Defines = { "PDX_SNOW" "PDX_MESH_UV1" "APDC_CITY_HEIGHT_ANCHORS" }
}
# APDC_CITY_STREET_GRID_END
