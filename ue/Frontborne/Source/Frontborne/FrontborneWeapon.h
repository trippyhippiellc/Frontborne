// Frontborne - weapon data. One hardcoded default rifle for the first UE5 skeleton.
// Values are Frontborne's own. See docs/RESEARCH/SOLDIER-FRONT-RULES.md for the design study.
#pragma once

#include "CoreMinimal.h"
#include "FrontborneWeapon.generated.h"

USTRUCT(BlueprintType)
struct FFrontborneWeaponData
{
	GENERATED_BODY()

	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Weapon")
	FString DisplayName = TEXT("K-12 Ranger");

	// Damage before the hit-zone multiplier.
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Weapon")
	float Damage = 30.0f;

	// Head hits multiply the body damage by this value.
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Weapon")
	float HeadshotMultiplier = 2.5f;

	// Rounds per minute.
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Weapon")
	float FireRate = 600.0f;

	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Weapon")
	int32 MagazineSize = 30;

	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Weapon")
	int32 ReserveAmmo = 120;

	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Weapon")
	float ReloadTime = 2.2f;

	// Half-angle of the shot cone in degrees (standing).
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Weapon")
	float BaseSpreadDegrees = 0.35f;

	// Upward camera kick for each shot, in degrees.
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Weapon")
	float RecoilPitchDegrees = 0.45f;

	// Maximum left/right camera kick for each shot, in degrees.
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Weapon")
	float RecoilYawDegrees = 0.18f;

	FORCEINLINE float GetFireInterval() const
	{
		return FireRate > 0.0f ? 60.0f / FireRate : 0.1f;
	}

	static FFrontborneWeaponData DefaultRifle()
	{
		FFrontborneWeaponData W;
		W.DisplayName = TEXT("K-12 Ranger");
		W.Damage = 30.0f;
		W.HeadshotMultiplier = 2.5f;
		W.FireRate = 600.0f;
		W.MagazineSize = 30;
		W.ReserveAmmo = 120;
		W.ReloadTime = 2.2f;
		W.BaseSpreadDegrees = 0.35f;
		W.RecoilPitchDegrees = 0.45f;
		W.RecoilYawDegrees = 0.18f;
		return W;
	}
};
