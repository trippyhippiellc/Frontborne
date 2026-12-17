#include "FrontborneCharacter.h"

#include "Camera/CameraComponent.h"
#include "CollisionQueryParams.h"
#include "Components/CapsuleComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/World.h"
#include "Engine/DamageEvents.h"
#include "FrontborneGameMode.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/Controller.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Math/RotationMatrix.h"

AFrontborneCharacter::AFrontborneCharacter()
{
	PrimaryActorTick.bCanEverTick = true;

	GetCapsuleComponent()->InitCapsuleSize(34.0f, 88.0f);

	bUseControllerRotationYaw = true;
	bUseControllerRotationPitch = false;
	bUseControllerRotationRoll = false;

	GetCharacterMovement()->bOrientRotationToMovement = false;
	GetCharacterMovement()->MaxWalkSpeed = 450.0f;
	GetCharacterMovement()->NavAgentProps.bCanCrouch = true;

	// There is no skeletal mesh asset in this skeleton. Keep it hidden.
	GetMesh()->SetVisibility(false);
	GetMesh()->SetCollisionEnabled(ECollisionEnabled::NoCollision);

	FirstPersonCamera = CreateDefaultSubobject<UCameraComponent>(TEXT("FirstPersonCamera"));
	FirstPersonCamera->SetupAttachment(GetCapsuleComponent());
	FirstPersonCamera->SetRelativeLocation(FVector(0.0f, 0.0f, 64.0f));
	FirstPersonCamera->bUsePawnControlRotation = true;

	Weapon = FFrontborneWeaponData::DefaultRifle();
	AmmoInMagazine = Weapon.MagazineSize;
	ReserveAmmo = Weapon.ReserveAmmo;
}

void AFrontborneCharacter::BeginPlay()
{
	Super::BeginPlay();

	Health = MaxHealth;
	AmmoInMagazine = Weapon.MagazineSize;
	ReserveAmmo = Weapon.ReserveAmmo;
	bReloading = false;
	bWantsToFire = false;
	bWantsToSprint = false;
	NextFireTime = 0.0f;
	ReloadEndTime = 0.0f;

	// The skeleton uses the empty engine Entry map and builds the arena in code.
	// Put the player above the procedural floor and look at +X (the target range).
	SetActorLocation(FVector(0.0f, 0.0f, 110.0f), false, nullptr, ETeleportType::TeleportPhysics);
	if (AController* C = GetController())
	{
		C->SetControlRotation(FRotator(0.0f, 0.0f, 0.0f));
	}
}

void AFrontborneCharacter::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
	Super::SetupPlayerInputComponent(PlayerInputComponent);
	if (!PlayerInputComponent)
	{
		return;
	}

	PlayerInputComponent->BindAxis(TEXT("MoveForward"), this, &AFrontborneCharacter::MoveForward);
	PlayerInputComponent->BindAxis(TEXT("MoveRight"), this, &AFrontborneCharacter::MoveRight);
	PlayerInputComponent->BindAxis(TEXT("Turn"), this, &AFrontborneCharacter::Turn);
	PlayerInputComponent->BindAxis(TEXT("LookUp"), this, &AFrontborneCharacter::LookUp);

	PlayerInputComponent->BindAction(TEXT("Jump"), IE_Pressed, this, &ACharacter::Jump);
	PlayerInputComponent->BindAction(TEXT("Jump"), IE_Released, this, &ACharacter::StopJumping);
	PlayerInputComponent->BindAction(TEXT("Fire"), IE_Pressed, this, &AFrontborneCharacter::StartFire);
	PlayerInputComponent->BindAction(TEXT("Fire"), IE_Released, this, &AFrontborneCharacter::StopFire);
	PlayerInputComponent->BindAction(TEXT("Reload"), IE_Pressed, this, &AFrontborneCharacter::StartReload);
	PlayerInputComponent->BindAction(TEXT("Sprint"), IE_Pressed, this, &AFrontborneCharacter::StartSprint);
	PlayerInputComponent->BindAction(TEXT("Sprint"), IE_Released, this, &AFrontborneCharacter::StopSprint);
	PlayerInputComponent->BindAction(TEXT("Crouch"), IE_Pressed, this, &AFrontborneCharacter::StartCrouch);
	PlayerInputComponent->BindAction(TEXT("Crouch"), IE_Released, this, &AFrontborneCharacter::StopCrouch);
}

void AFrontborneCharacter::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (IsDead())
	{
		return;
	}

	const float Now = GetWorld()->GetTimeSeconds();
	if (bReloading && Now >= ReloadEndTime)
	{
		FinishReload();
	}

	GetCharacterMovement()->MaxWalkSpeed = (bWantsToSprint && !bIsCrouched) ? 650.0f : 450.0f;

	if (bWantsToFire && !bReloading && Now >= NextFireTime)
	{
		if (AmmoInMagazine > 0)
		{
			FireShot();
		}
		else if (ReserveAmmo > 0)
		{
			StartReload();
		}
	}
}

void AFrontborneCharacter::MoveForward(float Value)
{
	if (IsDead() || !Controller || FMath::IsNearlyZero(Value))
	{
		return;
	}
	const FRotator YawRotation(0.0f, Controller->GetControlRotation().Yaw, 0.0f);
	const FVector Direction = FRotationMatrix(YawRotation).GetUnitAxis(EAxis::X);
	AddMovementInput(Direction, Value);
}

void AFrontborneCharacter::MoveRight(float Value)
{
	if (IsDead() || !Controller || FMath::IsNearlyZero(Value))
	{
		return;
	}
	const FRotator YawRotation(0.0f, Controller->GetControlRotation().Yaw, 0.0f);
	const FVector Direction = FRotationMatrix(YawRotation).GetUnitAxis(EAxis::Y);
	AddMovementInput(Direction, Value);
}

void AFrontborneCharacter::Turn(float Value)
{
	if (!IsDead())
	{
		AddControllerYawInput(Value);
	}
}

void AFrontborneCharacter::LookUp(float Value)
{
	if (!IsDead())
	{
		AddControllerPitchInput(Value);
	}
}

void AFrontborneCharacter::StartFire()
{
	if (IsDead())
	{
		return;
	}
	bWantsToFire = true;
	if (AmmoInMagazine <= 0 && !bReloading && ReserveAmmo > 0)
	{
		StartReload();
	}
}

void AFrontborneCharacter::StopFire()
{
	bWantsToFire = false;
}

void AFrontborneCharacter::StartReload()
{
	if (IsDead() || bReloading || AmmoInMagazine >= Weapon.MagazineSize || ReserveAmmo <= 0)
	{
		return;
	}
	bReloading = true;
	ReloadEndTime = GetWorld()->GetTimeSeconds() + Weapon.ReloadTime;
}

void AFrontborneCharacter::FinishReload()
{
	const int32 Needed = Weapon.MagazineSize - AmmoInMagazine;
	const int32 Taken = FMath::Min(Needed, ReserveAmmo);
	AmmoInMagazine += Taken;
	ReserveAmmo -= Taken;
	bReloading = false;
}

void AFrontborneCharacter::StartSprint()
{
	bWantsToSprint = true;
}

void AFrontborneCharacter::StopSprint()
{
	bWantsToSprint = false;
}

void AFrontborneCharacter::StartCrouch()
{
	if (!IsDead())
	{
		Crouch();
	}
}

void AFrontborneCharacter::StopCrouch()
{
	UnCrouch();
}

float AFrontborneCharacter::GetCurrentSpreadDegrees() const
{
	float Spread = Weapon.BaseSpreadDegrees;
	if (bIsCrouched)
	{
		Spread *= 0.6f;
	}

	const float Speed = GetVelocity().Size2D();
	if (Speed > 300.0f)
	{
		Spread *= 1.9f;
	}
	else if (Speed > 30.0f)
	{
		Spread *= 1.35f;
	}

	if (GetCharacterMovement() && GetCharacterMovement()->IsFalling())
	{
		Spread *= 2.2f;
	}
	return Spread;
}

void AFrontborneCharacter::FireShot()
{
	if (IsDead() || !FirstPersonCamera || AmmoInMagazine <= 0)
	{
		return;
	}

	const float Now = GetWorld()->GetTimeSeconds();
	NextFireTime = Now + Weapon.GetFireInterval();
	--AmmoInMagazine;

	const FVector Start = FirstPersonCamera->GetComponentLocation();
	const FRotator ViewRotation = GetControlRotation();
	const float SpreadRadians = FMath::DegreesToRadians(GetCurrentSpreadDegrees());
	const FVector ShotDirection = FMath::VRandCone(ViewRotation.Vector(), SpreadRadians);
	const FVector End = Start + ShotDirection * 20000.0f;

	FCollisionQueryParams Params(FName(TEXT("FrontborneFire")), true, this);
	FHitResult Hit;
	if (GetWorld()->LineTraceSingleByChannel(Hit, Start, End, ECC_Visibility, Params))
	{
		if (AFrontborneTargetDummy* Dummy = Cast<AFrontborneTargetDummy>(Hit.GetActor()))
		{
			const bool bHeadshot = (Hit.GetComponent() == Dummy->GetHeadMesh());
			const float FinalDamage = Weapon.Damage * (bHeadshot ? Weapon.HeadshotMultiplier : 1.0f);
			Dummy->ApplyHit(FinalDamage, bHeadshot, this);
		}
	}

	// Camera recoil: climb up, with a small random side kick.
	if (AController* C = GetController())
	{
		FRotator ControlRotation = C->GetControlRotation();
		ControlRotation.Pitch = FMath::Clamp(ControlRotation.Pitch + Weapon.RecoilPitchDegrees, -80.0f, 80.0f);
		ControlRotation.Yaw += FMath::FRandRange(-Weapon.RecoilYawDegrees, Weapon.RecoilYawDegrees);
		C->SetControlRotation(ControlRotation);
	}
}

float AFrontborneCharacter::TakeDamage(float DamageAmount, FDamageEvent const& DamageEvent, AController* EventInstigator,
	AActor* DamageCauser)
{
	if (Health <= 0 || DamageAmount <= 0.0f)
	{
		return 0.0f;
	}

	const float Applied = FMath::Min(DamageAmount, static_cast<float>(Health));
	Health = FMath::Max(0, Health - FMath::RoundToInt(DamageAmount));
	if (Health <= 0)
	{
		bWantsToFire = false;
		bReloading = false;
		bWantsToSprint = false;
		if (AFrontborneGameMode* GM = Cast<AFrontborneGameMode>(UGameplayStatics::GetGameMode(this)))
		{
			GM->OnPlayerDied(this);
		}
	}
	return Applied;
}

void AFrontborneCharacter::ResetForRespawn()
{
	Health = MaxHealth;
	AmmoInMagazine = Weapon.MagazineSize;
	ReserveAmmo = Weapon.ReserveAmmo;
	bReloading = false;
	bWantsToFire = false;
	bWantsToSprint = false;
	NextFireTime = 0.0f;
	ReloadEndTime = 0.0f;
	UnCrouch();
	SetActorLocation(FVector(0.0f, 0.0f, 110.0f), false, nullptr, ETeleportType::TeleportPhysics);
	if (AController* C = GetController())
	{
		C->SetControlRotation(FRotator(0.0f, 0.0f, 0.0f));
	}
}
