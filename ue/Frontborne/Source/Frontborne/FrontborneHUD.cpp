#include "FrontborneHUD.h"

#include "Engine/Canvas.h"
#include "Engine/World.h"
#include "FrontborneCharacter.h"
#include "FrontborneGameMode.h"
#include "FrontborneWeapon.h"
#include "GameFramework/PlayerController.h"

void AFrontborneHUD::DrawHUD()
{
	Super::DrawHUD();
	if (!Canvas)
	{
		return;
	}

	const float W = static_cast<float>(Canvas->SizeX);
	const float H = static_cast<float>(Canvas->SizeY);

	// Crosshair dot.
	DrawRect(FLinearColor::White, W * 0.5f - 2.0f, H * 0.5f - 2.0f, 4.0f, 4.0f);

	AFrontborneCharacter* Character = PlayerOwner ? Cast<AFrontborneCharacter>(PlayerOwner->GetPawn()) : nullptr;
	if (!Character)
	{
		return;
	}

	const FFrontborneWeaponData& Weapon = Character->GetWeapon();
	const FLinearColor White = FLinearColor::White;
	const FLinearColor Accent = FLinearColor(1.0f, 0.8f, 0.25f);
	const FLinearColor Soft = FLinearColor(0.85f, 0.9f, 1.0f);

	// Health bottom-left.
	DrawText(FString::Printf(TEXT("HP %d"), Character->GetHealth()), White, 36.0f, H - 84.0f, nullptr, 2.0f);

	// Weapon and ammo bottom-right.
	DrawText(FString::Printf(TEXT("%s  %d / %d"), *Weapon.DisplayName, Character->GetAmmo(), Weapon.MagazineSize), White,
		W - 430.0f, H - 84.0f, nullptr, 2.0f);

	// Score and goal top-left / top-center.
	DrawText(FString::Printf(TEXT("SCORE %d"), Character->GetScore()), Accent, 36.0f, 30.0f, nullptr, 2.2f);

	if (AFrontborneGameMode* GM = Cast<AFrontborneGameMode>(GetWorld() ? GetWorld()->GetAuthGameMode() : nullptr))
	{
		DrawText(FString::Printf(TEXT("DEATHMATCH - FIRST TO %d  (KILL 2, HEADSHOT +1)"), GM->GetScoreGoal()), Soft,
			W * 0.5f - 300.0f, 26.0f, nullptr, 1.3f);

		if (GM->IsMatchOver())
		{
			DrawText(TEXT("MATCH OVER - FRONTBORNE WINS"), Accent, W * 0.5f - 260.0f, H * 0.5f - 96.0f, nullptr, 2.6f);
			DrawText(TEXT("NEXT MATCH STARTS IN A FEW SECONDS"), White, W * 0.5f - 190.0f, H * 0.5f - 44.0f, nullptr, 1.4f);
		}
	}

	if (Character->IsDead())
	{
		DrawText(TEXT("ELIMINATED - RESPAWNING"), FLinearColor(1.0f, 0.25f, 0.25f), W * 0.5f - 200.0f, H * 0.5f - 110.0f,
			nullptr, 1.8f);
	}
	else if (Character->IsReloading())
	{
		DrawText(TEXT("RELOADING"), Accent, W * 0.5f - 54.0f, H * 0.5f + 48.0f, nullptr, 1.6f);
	}

	// Controls reminder.
	DrawText(TEXT("WASD MOVE   MOUSE LOOK   LMB FIRE   R RELOAD   SHIFT SPRINT   CTRL CROUCH   SPACE JUMP"), Soft,
		36.0f, H - 28.0f, nullptr, 1.0f);
}
