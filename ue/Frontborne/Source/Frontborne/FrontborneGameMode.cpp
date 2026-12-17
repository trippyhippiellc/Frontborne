#include "FrontborneGameMode.h"

#include "Components/LightComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/SceneComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/PointLight.h"
#include "Engine/StaticMesh.h"
#include "Engine/StaticMeshActor.h"
#include "Engine/World.h"
#include "FrontborneCharacter.h"
#include "FrontborneHUD.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "UObject/ConstructorHelpers.h"

// ---------------------------------------------------------------------------
// Target dummy
// ---------------------------------------------------------------------------

AFrontborneTargetDummy::AFrontborneTargetDummy()
{
	PrimaryActorTick.bCanEverTick = true;

	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent = Root;

	BodyMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Body"));
	BodyMesh->SetupAttachment(Root);

	HeadMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Head"));
	HeadMesh->SetupAttachment(Root);

	static ConstructorHelpers::FObjectFinder<UStaticMesh> CubeFinder(TEXT("/Engine/BasicShapes/Cube.Cube"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> SphereFinder(TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	if (CubeFinder.Succeeded())
	{
		BodyMesh->SetStaticMesh(CubeFinder.Object);
	}
	if (SphereFinder.Succeeded())
	{
		HeadMesh->SetStaticMesh(SphereFinder.Object);
	}

	// Cube is 100 cm on each side. Body is 60 x 60 x 140 cm; head is a 38 cm sphere.
	BodyMesh->SetRelativeLocation(FVector(0.0f, 0.0f, 70.0f));
	BodyMesh->SetRelativeScale3D(FVector(0.6f, 0.6f, 1.4f));
	HeadMesh->SetRelativeLocation(FVector(0.0f, 0.0f, 162.0f));
	HeadMesh->SetRelativeScale3D(FVector(0.38f, 0.38f, 0.38f));

	UStaticMeshComponent* Parts[] = { BodyMesh.Get(), HeadMesh.Get() };
	for (UStaticMeshComponent* Part : Parts)
	{
		Part->SetMobility(EComponentMobility::Movable);
		Part->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
		Part->SetCollisionObjectType(ECC_WorldDynamic);
		Part->SetCollisionResponseToAllChannels(ECR_Block);
	}
}

UStaticMeshComponent* AFrontborneTargetDummy::GetHeadMesh() const
{
	return HeadMesh.Get();
}

void AFrontborneTargetDummy::ApplyHit(float Damage, bool bHeadshot, AFrontborneCharacter* Killer)
{
	if (bDead || Damage <= 0.0f)
	{
		return;
	}

	Health -= Damage;
	if (Health > 0.0f)
	{
		return;
	}

	bDead = true;
	RespawnRemaining = RespawnDelay;
	SetActorHiddenInGame(true);
	SetActorEnableCollision(false);

	if (AFrontborneGameMode* GM = GetWorld() ? Cast<AFrontborneGameMode>(GetWorld()->GetAuthGameMode()) : nullptr)
	{
		GM->OnTargetKilled(Killer, bHeadshot);
	}
}

void AFrontborneTargetDummy::ResetDummy()
{
	Health = MaxHealth;
	RespawnRemaining = 0.0f;
	bDead = false;
	SetActorHiddenInGame(false);
	SetActorEnableCollision(true);
}

void AFrontborneTargetDummy::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!bDead)
	{
		return;
	}

	const AFrontborneGameMode* GM = GetWorld() ? Cast<AFrontborneGameMode>(GetWorld()->GetAuthGameMode()) : nullptr;
	if (GM && GM->IsMatchOver())
	{
		return;
	}

	RespawnRemaining -= DeltaSeconds;
	if (RespawnRemaining <= 0.0f)
	{
		ResetDummy();
	}
}

// ---------------------------------------------------------------------------
// Game mode
// ---------------------------------------------------------------------------

AFrontborneGameMode::AFrontborneGameMode()
{
	PrimaryActorTick.bCanEverTick = true;
	DefaultPawnClass = AFrontborneCharacter::StaticClass();
	HUDClass = AFrontborneHUD::StaticClass();
}

void AFrontborneGameMode::BeginPlay()
{
	Super::BeginPlay();

	CubeMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	SphereMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Sphere.Sphere"));

	SpawnArena();
	SpawnDummies();
}

AStaticMeshActor* AFrontborneGameMode::SpawnBox(const FVector& Location, const FVector& Scale)
{
	UWorld* World = GetWorld();
	if (!World || !CubeMesh)
	{
		return nullptr;
	}

	AStaticMeshActor* Box = World->SpawnActor<AStaticMeshActor>(AStaticMeshActor::StaticClass(), Location, FRotator::ZeroRotator);
	if (!Box)
	{
		return nullptr;
	}

	UStaticMeshComponent* Mesh = Box->GetStaticMeshComponent();
	if (Mesh)
	{
		Mesh->SetMobility(EComponentMobility::Movable);
		Mesh->SetStaticMesh(CubeMesh);
		Mesh->SetCollisionProfileName(TEXT("BlockAll"));
	}
	Box->SetActorScale3D(Scale);
	return Box;
}

void AFrontborneGameMode::SpawnArena()
{
	// Floor: 42 m x 42 m, top surface at Z = 0.
	SpawnBox(FVector(0.0f, 0.0f, -25.0f), FVector(42.0f, 42.0f, 0.5f));

	// Outer walls (6 m high).
	SpawnBox(FVector(2150.0f, 0.0f, 300.0f), FVector(0.6f, 44.0f, 6.0f));
	SpawnBox(FVector(-2150.0f, 0.0f, 300.0f), FVector(0.6f, 44.0f, 6.0f));
	SpawnBox(FVector(0.0f, 2150.0f, 300.0f), FVector(44.0f, 0.6f, 6.0f));
	SpawnBox(FVector(0.0f, -2150.0f, 300.0f), FVector(44.0f, 0.6f, 6.0f));

	// Cover boxes.
	SpawnBox(FVector(700.0f, 650.0f, 100.0f), FVector(2.0f, 2.0f, 2.0f));
	SpawnBox(FVector(700.0f, -650.0f, 100.0f), FVector(2.0f, 2.0f, 2.0f));
	SpawnBox(FVector(1350.0f, 0.0f, 75.0f), FVector(3.0f, 3.0f, 1.5f));
	SpawnBox(FVector(-350.0f, 550.0f, 150.0f), FVector(3.0f, 2.0f, 3.0f));
	SpawnBox(FVector(-350.0f, -550.0f, 150.0f), FVector(3.0f, 2.0f, 3.0f));
	SpawnBox(FVector(200.0f, 0.0f, 60.0f), FVector(1.5f, 4.5f, 1.2f));

	// One movable sun and two point lights. No baked lighting, no Lumen.
	UWorld* World = GetWorld();
	if (!World)
	{
		return;
	}

	if (ADirectionalLight* Sun = World->SpawnActor<ADirectionalLight>(FVector(0.0f, 0.0f, 1200.0f), FRotator(-48.0f, -35.0f, 0.0f)))
	{
		if (ULightComponent* Light = Sun->GetLightComponent())
		{
			Light->SetMobility(EComponentMobility::Movable);
			Light->SetIntensity(6.0f);
		}
	}

	const FVector LampSpots[] = { FVector(550.0f, 0.0f, 520.0f), FVector(1200.0f, 0.0f, 450.0f) };
	for (const FVector& Spot : LampSpots)
	{
		if (APointLight* Lamp = World->SpawnActor<APointLight>(Spot, FRotator::ZeroRotator))
		{
			if (UPointLightComponent* Point = Cast<UPointLightComponent>(Lamp->GetLightComponent()))
			{
				Point->SetMobility(EComponentMobility::Movable);
				Point->SetIntensity(3000.0f);
				Point->SetAttenuationRadius(3500.0f);
			}
		}
	}
}

void AFrontborneGameMode::SpawnDummies()
{
	UWorld* World = GetWorld();
	if (!World)
	{
		return;
	}

	const FVector Spots[] = {
		FVector(550.0f, 180.0f, 0.0f),
		FVector(550.0f, -180.0f, 0.0f),
		FVector(900.0f, 0.0f, 0.0f),
		FVector(1200.0f, 320.0f, 0.0f),
		FVector(1200.0f, -320.0f, 0.0f)
	};

	for (const FVector& Spot : Spots)
	{
		if (AFrontborneTargetDummy* Dummy = World->SpawnActor<AFrontborneTargetDummy>(Spot, FRotator(0.0f, 180.0f, 0.0f)))
		{
			Dummies.Add(Dummy);
		}
	}
}

void AFrontborneGameMode::OnTargetKilled(AFrontborneCharacter* Killer, bool bHeadshot)
{
	if (!Killer || bMatchOver)
	{
		return;
	}

	// Soldier Front style Team Deathmatch points: 2 for a kill, +1 for a headshot.
	Killer->AddScore(2 + (bHeadshot ? 1 : 0));
	if (Killer->GetScore() >= ScoreGoal)
	{
		bMatchOver = true;
		MatchEndTime = GetWorld()->GetTimeSeconds();
	}
}

void AFrontborneGameMode::OnPlayerDied(AFrontborneCharacter* Victim)
{
	(void)Victim;
	PlayerRespawnAt = GetWorld()->GetTimeSeconds() + 2.5f;
}

void AFrontborneGameMode::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);

	UWorld* World = GetWorld();
	if (!World)
	{
		return;
	}

	const float Now = World->GetTimeSeconds();
	AFrontborneCharacter* Player = Cast<AFrontborneCharacter>(UGameplayStatics::GetPlayerCharacter(this, 0));

	if (PlayerRespawnAt > 0.0f && Now >= PlayerRespawnAt && Player)
	{
		PlayerRespawnAt = -1.0f;
		Player->ResetForRespawn();
	}

	if (bMatchOver && Now >= MatchEndTime + 6.0f)
	{
		ResetMatch();
	}
}

void AFrontborneGameMode::ResetMatch()
{
	bMatchOver = false;
	MatchEndTime = 0.0f;
	PlayerRespawnAt = -1.0f;

	if (AFrontborneCharacter* Player = Cast<AFrontborneCharacter>(UGameplayStatics::GetPlayerCharacter(this, 0)))
	{
		Player->ResetScore();
		Player->ResetForRespawn();
	}

	for (const TObjectPtr<AFrontborneTargetDummy>& Dummy : Dummies)
	{
		if (Dummy)
		{
			Dummy->ResetDummy();
		}
	}
}
