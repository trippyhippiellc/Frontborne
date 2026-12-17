// Frontborne - first-person character: movement, hitscan fire, recoil, spread, health.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "FrontborneWeapon.h"
#include "FrontborneCharacter.generated.h"

class UCameraComponent;
class UInputComponent;

UCLASS()
class FRONTBORNE_API AFrontborneCharacter : public ACharacter
{
	GENERATED_BODY()

public:
	AFrontborneCharacter();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void SetupPlayerInputComponent(UInputComponent* PlayerInputComponent) override;
	virtual float TakeDamage(float DamageAmount, struct FDamageEvent const& DamageEvent, class AController* EventInstigator,
		AActor* DamageCauser) override;

	int32 GetHealth() const { return Health; }
	int32 GetMaxHealth() const { return MaxHealth; }
	int32 GetAmmo() const { return AmmoInMagazine; }
	int32 GetScore() const { return Score; }
	const FFrontborneWeaponData& GetWeapon() const { return Weapon; }
	bool IsReloading() const { return bReloading; }
	bool IsDead() const { return Health <= 0; }

	void AddScore(int32 Points) { Score += Points; }
	void ResetScore() { Score = 0; }
	void ResetForRespawn();

private:
	void MoveForward(float Value);
	void MoveRight(float Value);
	void Turn(float Value);
	void LookUp(float Value);
	void StartFire();
	void StopFire();
	void StartReload();
	void FinishReload();
	void StartSprint();
	void StopSprint();
	void StartCrouch();
	void StopCrouch();
	void FireShot();
	float GetCurrentSpreadDegrees() const;

	UPROPERTY(VisibleAnywhere, Category = "Frontborne")
	TObjectPtr<UCameraComponent> FirstPersonCamera;

	UPROPERTY(EditDefaultsOnly, Category = "Frontborne")
	FFrontborneWeaponData Weapon;

	UPROPERTY(VisibleAnywhere, Category = "Frontborne")
	int32 Health = 100;

	UPROPERTY(VisibleAnywhere, Category = "Frontborne")
	int32 MaxHealth = 100;

	UPROPERTY(VisibleAnywhere, Category = "Frontborne")
	int32 AmmoInMagazine = 30;

	UPROPERTY(VisibleAnywhere, Category = "Frontborne")
	int32 ReserveAmmo = 120;

	UPROPERTY(VisibleAnywhere, Category = "Frontborne")
	int32 Score = 0;

	bool bWantsToFire = false;
	bool bWantsToSprint = false;
	bool bReloading = false;
	float NextFireTime = 0.0f;
	float ReloadEndTime = 0.0f;
};
