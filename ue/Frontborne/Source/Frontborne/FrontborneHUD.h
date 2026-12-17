// Frontborne - minimal canvas HUD: health, ammo, score, crosshair dot, match state.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/HUD.h"
#include "FrontborneHUD.generated.h"

UCLASS()
class FRONTBORNE_API AFrontborneHUD : public AHUD
{
	GENERATED_BODY()

public:
	virtual void DrawHUD() override;
};
